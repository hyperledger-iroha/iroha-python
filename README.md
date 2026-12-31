# Python library for Hyperledger Iroha

Python client library for **Hyperledger Iroha 1.x** — see
[`hyperledger-iroha/iroha-python`](https://github.com/hyperledger-iroha/iroha-python)
(`iroha1-main` branch) and the node implementation in
[`hyperledger-iroha/iroha`](https://github.com/hyperledger-iroha/iroha).

This library keeps the exact same wire protocol and public API
(`Iroha`, `IrohaCrypto`, `IrohaGrpc` — commands, queries, transactions,
signatures), modernized so it works on current Python versions and
toolchains:

- dependencies updated to current releases (`protobuf` 7.x, `grpcio` 1.85+,
  `PyNaCl` 1.5+), protobuf stubs regenerated — **no schema or API changes**
- packaging fixed (`pip install .` works again, `grpcio` dependency
  declared, `python_requires>=3.10`)
- test suite expanded: unit tests plus integration tests that run against
  a real Iroha node in CI
- GitHub Actions CI: unit tests on Python 3.10–3.13, dockerized
  `hyperledger/iroha:1.6.0` integration job, package build, pip-audit
- bug fix: `is_sha2_signature_valid` no longer raises on invalid input

## Requirements

- Python 3.10 or newer
- A running Iroha 1.x node — see [Getting an Iroha node](#getting-an-iroha-node)

## Installation

```bash
pip install iroha
```

…or install from a local clone:

```bash
git clone https://github.com/hyperledger-iroha/iroha-python
cd iroha-python
pip install -e .
```

Both routes install the same public API (`Iroha`, `IrohaCrypto`,
`IrohaGrpc`).

## Getting an Iroha node

This library talks to an Iroha **1.x** node over gRPC (Torii, port 50051).
You need one of:

- **Official image** — `docker/docker-compose.yaml` brings up a ready-made
  single-node network with Postgres using
  [`hyperledger/iroha:1.6.0`](https://github.com/hyperledger-iroha/iroha):

  ```bash
  cd docker && docker compose up -d
  ```

- **Any other Iroha 1.x deployment** — point `IrohaGrpc` at its Torii
  address.

## Quick start

```python
from iroha import Iroha, IrohaCrypto, IrohaGrpc

iroha = Iroha('alice@test')
net = IrohaGrpc('127.0.0.1:50051')

alice_key = IrohaCrypto.private_key()
alice_tx = iroha.transaction(
    [iroha.command(
        'TransferAsset',
        src_account_id='alice@test',
        dest_account_id='bob@test',
        asset_id='bitcoin#test',
        description='test',
        amount='1'
    )]
)
IrohaCrypto.sign_transaction(alice_tx, alice_key)
net.send_tx(alice_tx)

for status in net.tx_status_stream(alice_tx):
    print(status)  # ('COMMITTED', 5, 0)
```

Every library method has a docstring in
[`iroha/iroha.py`](iroha/iroha.py).

## Examples

Runnable examples live in [`examples/`](examples). Each connects to the host in
`IROHA_HOST_ADDR` (default `127.0.0.1`) and the port in `IROHA_PORT` (default
`50051`). `docker compose up` in `docker/` provides a node at these defaults.
`tls-example.py` needs a node with TLS enabled (default port `55552`), and
`add-syncing-peer.py` also needs a second node to add:

| Example | What it shows |
|---|---|
| [`tx-example.py`](examples/tx-example.py) | The basics: create asset/account, transfer, query balances |
| [`batch-example.py`](examples/batch-example.py) | Atomic and ordered batches of transactions submitted at once |
| [`mst-example.py`](examples/mst-example.py) | Multi-signature transactions requiring several keys |
| [`tx-ordering.py`](examples/tx-ordering.py) | Query pagination and custom result ordering |
| [`query-transactions.py`](examples/query-transactions.py) | Transaction history queries with time-range filters |
| [`blocks-query.py`](examples/blocks-query.py) | Fetching blocks one by one via `blocks_query` |
| [`infinite-blocks-stream.py`](examples/infinite-blocks-stream.py) | Subscribing to the live stream of newly committed blocks |
| [`add-syncing-peer.py`](examples/add-syncing-peer.py) | Adding a syncing peer to the network |
| [`tls-example.py`](examples/tls-example.py) | Connecting to Torii over TLS/mTLS |

A minimal transaction + query round-trip looks like this:

```python
from iroha import Iroha, IrohaCrypto, IrohaGrpc

iroha = Iroha('admin@test')
net = IrohaGrpc('127.0.0.1:50051')
admin_key = open('admin@test.priv').read().strip()  # hex private key

# send a transaction and wait for it to be committed
tx = iroha.transaction([
    iroha.command('SetAccountDetail',
                  account_id='admin@test', key='note', value='hello')
])
IrohaCrypto.sign_transaction(tx, admin_key)
net.send_tx(tx)
for status in net.tx_status_stream(tx):
    if status[0] == 'COMMITTED':
        break

# read it back with a signed query
query = iroha.query('GetAccountDetail', account_id='admin@test')
IrohaCrypto.sign_query(query, admin_key)
response = net.send_query(query)
print(response)
```

## Tests

```bash
pip install -e . -r dev-requirements.txt
pytest iroha/tests
```

- **Unit tests** (`iroha/tests/unit/`) run without external services and
  cover command/query factories, pagination, batches, and both signature
  schemes (ed25519/sha3 and ed25519/sha2).
- **Integration tests** (`iroha/tests/integration/`) are skipped unless a
  live node is provided:

```bash
IROHA_HOST_ADDR=127.0.0.1:50051 \
IROHA_ADMIN_PRIVATE_KEY=<hex private key of an admin account> \
pytest iroha/tests/integration
```

CI runs both: a pytest matrix on Python 3.10–3.13 and a job that brings up
`docker/docker-compose.yaml` (`hyperledger/iroha:1.6.0` + Postgres) before
running the full suite.

## Development

The checked-in `*_pb2.py` files are generated from `schema/*.proto`
(the Iroha shared model). To regenerate after a schema change:

```bash
pip install -r dev-requirements.txt
python scripts/download-schema.py   # optional: refresh schema/ from upstream
python scripts/compile-proto.py
```

## Links

- Repository: <https://github.com/hyperledger-iroha/iroha-python> (`iroha1-main`)
- Iroha 1.x node: <https://github.com/hyperledger-iroha/iroha>
- Documentation: <https://iroha.readthedocs.io/en/latest/>
- Wiki: <https://wiki.hyperledger.org/display/iroha/Hyperledger+Iroha>
