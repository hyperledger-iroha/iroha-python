# Copyright contributors to Hyperledger Iroha.
# SPDX-License-Identifier: Apache-2.0

"""Submit a finite workload to the SDK's disposable loopback network."""

import argparse
import json
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import contextmanager, nullcontext
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock, Thread
from time import monotonic, sleep
from uuid import uuid4

from iroha2 import Instruction, KeyPair

NUMERIC = {
    "RegisterAssetQuantity": ("q", 42),
    "RegisterAssetBigQuantity": ("q", 2**64 + 1),
    "RegisterAssetFixed": ("Numeric(2)", Decimal("1.25")),
}
OPERATIONS = (
    "RegisterAccount",
    "RegisterDomain",
    *NUMERIC,
    "RegisterAssetStore",
    "MintAsset",
    "TransferAsset",
)


def instructions(operation, owner):
    """Create an independent transaction with fresh identifiers."""
    domain = owner.split("@")[1]
    name = f"load{uuid4().hex}"
    definition = f"{name}#{domain}"
    asset = f"{name}##{owner}"
    if operation == "RegisterDomain":
        return [Instruction.register_domain(name)]
    if operation in NUMERIC:
        # RC1 creates the numeric asset on its first mint.
        kind, amount = NUMERIC[operation]
        return [
            Instruction.register_asset_definition(definition, kind),
            Instruction.mint_asset(amount, asset),
        ]
    if operation == "RegisterAssetStore":
        return [
            Instruction.register_asset_definition(definition, "Store"),
            Instruction.register_store_asset(asset, {"sample": name}),
        ]

    recipient = f"{KeyPair.random().public_key}@{domain}"
    register = Instruction.register_account(recipient)
    if operation == "RegisterAccount":
        return [register]
    create = Instruction.register_asset_definition(definition)
    if operation == "MintAsset":
        return [register, create, Instruction.mint_asset(1, f"{name}##{recipient}")]
    if operation == "TransferAsset":
        return [
            register,
            create,
            Instruction.mint_asset(5, asset),
            Instruction.transfer(1, asset, recipient),
        ]
    raise ValueError(f"Unknown operation {operation!r}")


class Status:
    """Count only this run's submissions and confirmations."""

    def __init__(self):
        self.lock = Lock()
        self.started = monotonic()
        self.attempted = self.committed = 0
        self.unconfirmed = {}
        self.confirmation_seconds = 0.0

    def submit(self, client, operation, batch):
        with self.lock:
            self.attempted += 1
        start = monotonic()
        try:
            client.submit_executable_only_success(batch)
        except RuntimeError:
            # The SDK reports both timeouts and rejections as RuntimeError.
            # A timed-out submission might still commit. Never resubmit it.
            with self.lock:
                self.unconfirmed[operation] = self.unconfirmed.get(operation, 0) + 1
        else:
            duration = monotonic() - start
            with self.lock:
                self.committed += 1
                self.confirmation_seconds += duration

    def snapshot(self):
        with self.lock:
            elapsed = monotonic() - self.started
            unconfirmed = sum(self.unconfirmed.values())
            return {
                "attempted": self.attempted,
                "committed": self.committed,
                "unconfirmed": unconfirmed,
                "unconfirmed_by_operation": self.unconfirmed.copy(),
                "in_flight": self.attempted - self.committed - unconfirmed,
                "elapsed_seconds": elapsed,
                "committed_tps": self.committed / elapsed if elapsed else 0,
                "mean_confirmation_ms": (
                    1000 * self.confirmation_seconds / self.committed
                    if self.committed
                    else None
                ),
            }


@contextmanager
def serve_status(status, port):
    """Expose counters only, on loopback, while daemon mode runs."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/":
                self.send_error(404)
                return
            body = json.dumps(status.snapshot()).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        thread = Thread(target=server.serve_forever, args=(0.05,))
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


def run(client, owner, args):
    status = Status()
    monitor = (
        serve_status(status, args.port) if args.mode == "daemon" else nullcontext()
    )
    with monitor, ThreadPoolExecutor(max_workers=args.workers) as pool:
        pending = set()
        next_start = monotonic()
        for _ in range(args.count):
            for operation in args.operation:
                if len(pending) == args.workers:
                    done, pending = wait(pending, return_when=FIRST_COMPLETED)
                    for future in done:
                        future.result()
                batch = instructions(operation, owner)
                delay = next_start - monotonic()
                if delay > 0:
                    sleep(delay)
                # Slow confirmations reduce throughput. Never burst to catch up.
                next_start = monotonic() + 1 / args.tps
                pending.add(pool.submit(status.submit, client, operation, batch))
        for future in pending:
            future.result()
        return status.snapshot()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("oneshot", "daemon"))
    parser.add_argument(
        "-o", "--operation", action="append", choices=OPERATIONS, required=True
    )
    parser.add_argument(
        "-c", "--count", type=int, default=1, help="rounds of all selected operations"
    )
    parser.add_argument(
        "-t", "--tps", type=float, default=2, help="aggregate submission rate"
    )
    parser.add_argument(
        "--workers", type=int, default=4, help="maximum in-flight transactions"
    )
    parser.add_argument(
        "--port", type=int, default=8084, help="loopback status port in daemon mode"
    )
    args = parser.parse_args(argv)
    if not 1 <= args.count * len(args.operation) <= 10000:
        parser.error("choose between 1 and 10000 transactions in total")
    if not 0.01 <= args.tps <= 1000:
        parser.error("tps must be between 0.01 and 1000")
    if not 1 <= args.workers <= 32:
        parser.error("workers must be between 1 and 32")
    if not 1 <= args.port <= 65535:
        parser.error("port must be between 1 and 65535")

    from tests import account_id, api_url, client

    if api_url != "http://127.0.0.1:8080/":
        parser.error("use the disposable integration network at 127.0.0.1:8080")
    result = run(client, account_id, args)
    print(json.dumps(result))
    return 1 if result["unconfirmed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
