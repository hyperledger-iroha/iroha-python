# Python library for Hyperledger Iroha

This is a source repository for HL Iroha Python library.

Currently, latest 
[HL Iroha release 1.6](https://github.com/hyperledger/iroha/releases) 
is supported. It can be used with one of official docker images:
- `hyperledger/iroha:latest`
- `hyperledger/iroha-burrow:latest` with Hyperledger-Burrow support (smart contracts).

The library works in Python 3 environment (Python 2 is not supported).

### Installation

```bash
pip install iroha
```

### Query the demo account

Use an Iroha 1 node running the [demo genesis](docker/iroha/genesis.block)
with its gRPC port available at `127.0.0.1:50051`. Run the example from the
repository root. The demo key is public and only suitable for local testing.
On your own network, use the private key of a registered signatory.

```python
from pathlib import Path
from iroha import Iroha, IrohaCrypto, IrohaGrpc

account = 'admin@test'
key = Path('docker/iroha/keys/admin@test.priv').read_text(encoding='ascii').strip()
query = Iroha(account).query('GetAccount', account_id=account)
IrohaCrypto.sign_query(query, key)
with IrohaGrpc('127.0.0.1:50051', timeout=10) as net:
    result = net.send_query(query)
if not result.HasField('account_response'):
    raise RuntimeError(result.error_response.message)
print(result.account_response.account.account_id)
```

See the [Iroha 1 examples](examples/README.md) for transaction status
checks after disconnects, block stream cancellation, multisignature
accounts and permissions.

All the library methods have docstrings in its source [iroha.py](iroha/iroha.py).

*The links above are broken outside the [hyperledger/iroha-python](https://github.com/hyperledger/iroha-python) GitHub repository.*

If you are interested in different HL Iroha client libraries you can check our [Wiki](https://wiki.hyperledger.org/display/iroha/Hyperledger+Iroha).
