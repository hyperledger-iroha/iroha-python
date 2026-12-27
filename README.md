# Iroha python

Python library for Hyperledger Iroha 2.

## Version

If you are using the latest iroha release, iroha2 MVP, then you should use the `main` branch. If you are using rc20 then you should use the 'stable' branch.

## Install

To build, use the nightly-2024-09-09 version of the rust toolchain. Set it as the default before executing the build steps. TODO, complete list of dependencies.

```sh
maturin build
pip install --break-system-packages target/wheels/iroha-0.1.0-cp312-cp312-manylinux_2_34_x86_64.whl
```

The exact path to the .whl file may vary. After an installation, do a small test to check the installation was successful. Normally, this test will display the library's contents:

```
python -c "import iroha2; print(dir(iroha2))"
['Account', 'AccountId', 'Asset', 'AssetDefinition', 'AssetDefinitionId', 'AssetId', 'AssetType', 'BlockHeader', 'Client', 'CommittedTransaction', 'DomainId', 'Instruction', 'KeyPair', 'Mintable', 'NewAssetDefinition', 'PrivateKey', 'PublicKey', 'Role', 'SignedTransaction', '__all__', '__builtins__', '__cached__', '__doc__', '__file__', '__loader__', '__name__', '__package__', '__path__', '__spec__', 'hash', 'iroha2']
```

If there was no error, you should be able to use iroha-python library.
You may also see an error that ends like this:

```
ModuleNotFoundError: No module named 'iroha2'
```

This means that the pip install did not work properly.

## Changing a built-in chain parameter

Build an instruction with the field name and an integer value. Constructing it
does not contact a peer. On a running network the default executor requires
`CanSetParameters` for the submitting account.

```python
from iroha2 import Instruction

change = Instruction.set_parameter("block.max_transactions", 512)
# Submit through a configured, authorized client when ready.
# tx_hash = client.submit_executable_only_success(change)
```

The SDK for Iroha 2 RC1 accepts the following names. Values must fit in an
unsigned 64-bit integer. Booleans and floating-point values are rejected.

| Fields | Values |
| --- | --- |
| `sumeragi.block_time_ms`, `sumeragi.commit_time_ms`, `sumeragi.max_clock_drift_ms` | Non-negative milliseconds |
| `block.max_transactions`, `transaction.max_instructions` | Positive counts |
| `transaction.smart_contract_size`, `smart_contract.memory`, `executor.memory` | Positive byte limits |
| `smart_contract.fuel`, `executor.fuel` | Positive fuel limits |

The peer checks authority and applies its own validation rules. Custom
executor-defined parameters are outside this API.

## Running the tests

Running the tests requires you to have a running local test network of iroha. In the main iroha repository you must run 'scripts/test_env.py setup'. Then you can run the following command to run the python library test suite.

```sh
poetry run python -m pytest tests/
```