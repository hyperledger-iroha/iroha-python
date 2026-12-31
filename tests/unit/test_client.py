# Copyright contributors to Hyperledger Iroha.
# SPDX-License-Identifier: Apache-2.0

"""Check the actual SDK requests against a disposable loopback HTTP endpoint."""

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest
from iroha2 import AssetType, Client, Instruction, Mintable, SignedTransaction

from tests import account_id, chain_id, key_pair, password, web_login


@contextmanager
def endpoint(response, status=200, *, prefix=""):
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
            url = f"http://127.0.0.1:{server.server_port}/{prefix}"
            yield (
                Client.create(key_pair, account_id, web_login, password, url, chain_id),
                requests,
            )
        finally:
            server.shutdown()
            thread.join()


def test_asset_id_projection():
    # Captured from the data model in the reported RC2 revision 4672d14d5.
    # SignedQuery::decode_all validated each POST. The RC2 predicate and
    # selector ran on apple (123) and pear (456), then QueryResponse::Iterable
    # encoded the results. Split the frames at ID boundaries for readability.
    domain = b"\x28wonderland"
    public_key = b"\x00\x80" + bytes.fromhex(account_id.split("@")[0][6:])
    owner = domain + public_key
    other = b"\x18garden" + public_key
    apple = owner + domain + b"\x14apple"
    pear = other + domain + b"\x10pear"
    garden_id = account_id.replace("@wonderland", "@garden")
    apple_id = f"apple##{account_id}"
    pear_id = f"pear#wonderland#{garden_id}"

    # QueryRequest::Start(FindAssets), conjunction, selector tuple [Id(Atom)],
    # followed by default pagination, sorting and fetch size.
    find_assets = owner + bytes.fromhex("010202")
    select_id = bytes.fromhex("040100") + bytes(11)
    by_owner = bytes.fromhex("040001010000")
    with endpoint(bytes.fromhex("01040a08") + apple + pear + bytes(9)) as (
        client,
        requests,
    ):
        assert client.query_all_assets() == [apple_id, pear_id]
    (request,) = requests
    assert request[:2] == ("POST", "/query")
    assert request[2].endswith(find_assets + b"\x00" + select_id)

    for account, encoded, asset, expected in [
        (account_id, owner, apple, apple_id),
        (garden_id, other, pear, pear_id),
    ]:
        with endpoint(bytes.fromhex("01040a04") + asset + bytes(9)) as (
            client,
            requests,
        ):
            assert client.query_all_assets_owned_by_account(account) == [expected]
        (request,) = requests
        assert request[:2] == ("POST", "/query")
        assert request[2].endswith(find_assets + by_owner + encoded + select_id)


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


@pytest.mark.parametrize("prefix", ["torii/peer", "torii/peer/", "torii/peer?lang=en"])
def test_status_preserves_proxy_path(prefix):
    with endpoint(bytes(11), prefix=prefix) as (client, requests):
        assert client.get_status()["blocks"] == 0
    assert requests == [("GET", "/torii/peer/status", b"")]


@pytest.mark.parametrize("url", ["ws://127.0.0.1:8080/", "file:///tmp/torii/"])
def test_client_rejects_non_http_urls(url):
    with pytest.raises(ValueError, match="api_url"):
        Client.create(key_pair, account_id, web_login, password, url, chain_id)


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


# The two SCALE variant tags after SetParameter identify the group and field.
PARAMETERS = [
    ("sumeragi.block_time_ms", 0, 0),
    ("sumeragi.commit_time_ms", 0, 1),
    ("sumeragi.max_clock_drift_ms", 0, 2),
    ("block.max_transactions", 1, 0),
    ("transaction.max_instructions", 2, 0),
    ("transaction.smart_contract_size", 2, 1),
    ("smart_contract.fuel", 3, 0),
    ("smart_contract.memory", 3, 1),
    ("executor.fuel", 4, 0),
    ("executor.memory", 4, 1),
]


def test_signed_chain_parameters():
    with endpoint(b"") as (client, requests):
        for name, group, field in PARAMETERS:
            value = 0 if group == 0 else 2**32 + 17
            client.submit_executable(Instruction.set_parameter(name, value))
            body = requests[-1][2]
            # Executable::Instructions, one instruction, SetParameter, then its value.
            expected = bytes([0, 4, 10, group, field]) + value.to_bytes(8, "little")
            assert expected in body, name
            SignedTransaction.decode_hex(body.hex())
    assert len(requests) == len(PARAMETERS)


@pytest.mark.parametrize("name", [name for name, group, _ in PARAMETERS if group])
def test_chain_parameter_limits_require_positive_values(name):
    with pytest.raises(ValueError, match="must be positive"):
        Instruction.set_parameter(name, 0)


@pytest.mark.parametrize(
    ("value", "error"),
    [
        (True, TypeError),
        (1.5, TypeError),
        ("5", TypeError),
        (-1, OverflowError),
        (2**64, OverflowError),
    ],
)
def test_chain_parameter_requires_unsigned_integer(value, error):
    with pytest.raises(error):
        Instruction.set_parameter("block.max_transactions", value)


def test_unknown_chain_parameter():
    with pytest.raises(ValueError, match="unknown built-in"):
        Instruction.set_parameter("block.max_transaction", 5)
