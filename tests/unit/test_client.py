"""Check the actual SDK requests against a disposable loopback HTTP endpoint."""

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest
from iroha2 import AssetType, Client, Instruction, Mintable, SignedTransaction

from tests import account_id, chain_id, key_pair, password, web_login


@contextmanager
def endpoint(response, status=200):
    requests = []

    class Handler(BaseHTTPRequestHandler):
        def handle_request(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            requests.append((self.command, self.path, body))
            self.send_response(status)
            self.send_header("Content-Length", str(len(response)))
            self.end_headers()
            self.wfile.write(response)

        do_GET = do_POST = handle_request

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, args=(0.01,))
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/"
            yield (
                Client.create(key_pair, account_id, web_login, password, url, chain_id),
                requests,
            )
        finally:
            server.shutdown()
            thread.join()


def test_asset_id_projection():
    # SCALE QueryResponse::Iterable with one AssetId and no continuation.
    # The AssetId selector and batch format are shared by rc.1.5 and rc.2.0.
    domain = b"\x28wonderland"
    public_key = b"\x00\x80" + bytes.fromhex(account_id.split("@")[0][6:])
    owner = domain + public_key
    asset_id = owner + domain + b"\x14apple"
    response = b"\x01\x04\x0a\x04" + asset_id + bytes(9)
    with endpoint(response) as (client, requests):
        assert client.query_all_assets() == [f"apple##{account_id}"]
        assert client.query_all_assets_owned_by_account(account_id) == [
            f"apple##{account_id}"
        ]
    # QueryRequest::Start(FindAssets), conjunction, selector tuple [Id(Atom)],
    # followed by default pagination, sorting and fetch size.
    find_assets = bytes.fromhex("010202")
    select_id = bytes.fromhex("040100") + bytes(11)
    owner_predicate = bytes.fromhex("040001010000") + owner
    assert len(requests) == 2
    assert all(request[:2] == ("POST", "/query") for request in requests)
    assert requests[0][2].endswith(owner + find_assets + b"\x00" + select_id)
    assert requests[1][2].endswith(owner + find_assets + owner_predicate + select_id)


def test_status():
    # SCALE compact counters and seconds, then u32 nanos and compact round counters.
    response = bytes([4, 8, 12, 16, 20]) + (500).to_bytes(4, "little") + bytes([24, 28])
    with endpoint(response) as (client, requests):
        assert client.get_status() == {
            "peers": 1,
            "blocks": 2,
            "txs_approved": 3,
            "txs_rejected": 4,
            "uptime": {"secs": 5, "nanos": 500},
            "view_changes": 6,
            "queue_size": 7,
        }
    assert requests == [("GET", "/status", b"")]


def test_signed_asset_definition_options():
    register = Instruction.register_asset_definition
    asset = "coins#wonderland"
    metadata = {"label": "hello"}
    instructions = [
        register(asset),
        register(asset, value_type="q", mintable=True),
        register(asset, AssetType.numeric_fractional(0)),
        register(asset, "Numeric(2)", metadata, mintable=Mintable.ONCE),
        register(asset, "Store", metadata, mintable=False),
        register(asset, AssetType.store(), metadata),
    ]
    with endpoint(b"") as (client, requests):
        for instruction in instructions:
            client.submit_executable(instruction)

    # In the signed RC1.5 instruction, the name precedes the SCALE asset type,
    # mintability, optional logo and definition metadata. Avoid signing timestamps.
    frames = [body.split(b"\x28wonderland\x14coins", 1)[1] for _, _, body in requests]
    assert len(frames) == len(instructions)
    assert frames[0] == frames[1] == frames[2]
    assert frames[0].startswith(bytes.fromhex("00 01 00000000 00 00 00"))
    encoded_map = b'\x04\x14label\x1c"hello"'
    assert frames[3].startswith(bytes.fromhex("00 01 02000000 01 00") + encoded_map)
    assert frames[4].startswith(bytes.fromhex("01 02 00") + encoded_map)
    assert frames[5].startswith(bytes.fromhex("01 00 00") + encoded_map)


def test_signed_metadata():
    metadata = {"purpose": "receipt", "attempt": 3}
    with endpoint(b"") as (client, requests):
        client.submit_executable(
            Instruction.register_domain("store"), metadata=metadata
        )
    assert len(requests) == 1
    assert SignedTransaction.decode_hex(requests[0][2].hex()).metadata == metadata


def test_failed_requests_keep_context():
    with endpoint(b"peer unavailable", status=503) as (client, _):
        with pytest.raises(RuntimeError, match="(?s)Status request failed.*503"):
            client.get_status()
        with pytest.raises(
            RuntimeError, match="(?s)Transaction submission failed.*503"
        ):
            client.submit_executable(Instruction.register_domain("store"))
