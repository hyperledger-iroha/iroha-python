# Hyperledger Iroha 1 Python client

Use this client to submit transactions and query a [Hyperledger Iroha 1.x node](https://github.com/hyperledger-iroha/iroha/tree/1.6.0)
over gRPC. The [`iroha1-main` branch](https://github.com/hyperledger-iroha/iroha-python/tree/iroha1-main)
contains the Iroha 1 client. The default branch, `main`, is for Iroha 2.

## Install from source

With Python 3.10 or newer, run these commands in a POSIX shell.

```sh
git clone --branch iroha1-main --single-branch https://github.com/hyperledger-iroha/iroha-python.git
cd iroha-python
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
```

Run the remaining commands from the repository root with the virtual environment active.

## Query a local node

The Docker Compose example starts Iroha 1.6.0 and PostgreSQL. Its keys are
public test fixtures. Use them only with this disposable network.

```sh
docker compose -f docker/docker-compose.yaml up -d
```

Once Torii is listening on `127.0.0.1:50051`, query the `admin@test` account
created by the demo genesis block. This example should print `admin@test`.

```python
from pathlib import Path

from iroha import Iroha, IrohaCrypto, IrohaGrpc

account_id = "admin@test"
key = Path("docker/iroha/keys/admin@test.priv").read_text(encoding="ascii").strip()
client = Iroha(account_id)
net = IrohaGrpc("127.0.0.1:50051", timeout=10)
query = client.query("GetAccount", account_id=account_id)
IrohaCrypto.sign_query(query, key)
response = net.send_query(query)
if not response.HasField("account_response"):
    raise RuntimeError(response.error_response.message)
print(response.account_response.account.account_id)
```

See the [examples](https://github.com/hyperledger-iroha/iroha-python/tree/iroha1-main/examples)
for transactions, batches, pagination and block streams. The examples take
the host and port separately in `IROHA_HOST_ADDR` and `IROHA_PORT`.

To inspect the demo accounts, roles and assets without running a node, use
`python -m iroha.genesis docker/iroha/genesis.block`.

## Run the tests

Install the development dependencies and run the offline tests.

```sh
python -m pip install -r dev-requirements.txt
python -m pytest iroha/tests/unit scripts/test_schema.py
```

The integration tests create accounts and assets on the running demo node.
Unlike the examples, these tests take a complete Torii address.

```sh
IROHA_HOST_ADDR=127.0.0.1:50051 \
IROHA_ADMIN_PRIVATE_KEY="$(cat docker/iroha/keys/admin@test.priv)" \
python -m pytest iroha/tests/integration
```

To stop the demo and remove its data, run
`docker compose -f docker/docker-compose.yaml down -v`.

See the [build instructions](https://github.com/hyperledger-iroha/iroha-python/tree/iroha1-main/scripts)
to regenerate the protobuf modules or build a wheel.
