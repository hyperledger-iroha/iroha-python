# Python SDK recipes for Iroha 2

These recipes use the Iroha **2.0.0-rc.1.5** client in
[Cargo.lock](../Cargo.lock), commit `339a7fc5`. The wheel uses the Python
version spelling `2.0.0rc1.post5`. The final number identifies the incremental
release of RC1. Match the peer to this revision for full record queries and
transactions. RC2 changed the asset model. The two list methods request only
asset IDs, which have the same encoding in RC1.5 and RC2.0.

## Build and check the installed wheel

From this repository's root, with Python 3.12 and Rust 1.88.0 installed, run

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install 'maturin>=1.7,<2' pytest faker allure-pytest
out="$(mktemp -d)"
RUSTUP_TOOLCHAIN=1.88.0 maturin build --locked --interpreter python --out "$out"
python -m pip install "$out"/iroha2-*.whl
python -c 'from importlib.metadata import version; print(version("iroha2"))'
python -m pytest tests/unit
```

The unit tests use a local HTTP fixture. To run the following recipes, start a
disposable matching Iroha network with its default genesis and Torii at
`http://127.0.0.1:8080/`. The example account and its test credentials are
public in [tests](../tests/__init__.py). Use them only on a disposable network.

## Check status and list assets

```python
from tests import account_id, client

status = client.get_status()
print("Height", status["blocks"], "queued transactions", status["queue_size"])
print("All domains", client.query_all_domains())
print("Accounts", client.query_all_accounts_in_domain("wonderland"))
for asset_id in client.query_all_assets_owned_by_account(account_id):
    print(asset_id, client.query_asset(asset_id).value)
```

To use your own account, see `load_client` in [the transfer example](6.transfer.py).
Give it a text file containing a JSON object with `account_id`, `api_url` and
`chain_id`. Pass the matching `KeyPair`, web login and password separately at
runtime. The API URL must end in a slash. The signer needs permission to
register the objects used in the examples.

## Define an asset with Python arguments

Both `NewAssetDefinition` and `Instruction.register_asset_definition` accept
a string ID or an `AssetDefinitionId`. The default is an integer quantity
(`"q"`, equivalent to `"Numeric(0)"`) that can be minted repeatedly.

```python
from iroha2 import Instruction, Mintable, NewAssetDefinition

units = NewAssetDefinition("units#wonderland", value_type="q", mintable=True)
register = Instruction.register_asset_definition(
    "points#wonderland", value_type="Numeric(2)", mintable=Mintable.ONCE
)
```

Use `"Numeric"` for an unconstrained scale, `"Numeric(2)"` for up to two
decimal places or `"Store"` for a metadata map. The existing `AssetType`
constructors also work. Set `mintable=False` to prohibit minting entirely,
or pass `Mintable.ONCE` to allow one mint. In the instruction helper,
`mintable` is a keyword-only argument. The third positional argument remains
the metadata dictionary. Creating the instruction sends no transaction.

## Mint and transfer units

```sh
PYTHONPATH=. python docs-recipes/6.transfer.py
```

[The script](6.transfer.py) creates a fresh domain and recipient account,
registers a numeric definition, and mints five units for the sender. It then
submits `Instruction.transfer(2, source_asset_id, recipient_account_id)`.
The sender keeps three units and the recipient receives two. The recipient's
test key is discarded at exit.

Use `submit_executable_only_success` to wait for the committed block before
querying the result. `submit_executable` returns the transaction hash after
submission. A timeout can occur even when the network later commits the
transaction. Check its status before retrying.

## Store a certificate and read metadata

```sh
PYTHONPATH=. python docs-recipes/5.1.asset-metadata.py
python -m pytest tests/test_recipes.py
```

[The certificate example](5.1.asset-metadata.py) puts the issuer and field
names on the asset definition. An individual Store asset holds a title, year
and loan status. A separate dictionary on the signed transaction records the
purpose. Use string keys and JSON values. Every read returns a copy, so editing
a returned dictionary does not change the ledger. Metadata is visible to
readers of the relevant record. Keep credentials out of it.

The [integration tests](../tests/test_recipes.py) check ownership, balances,
registration metadata, the stored record and the transaction receipt.
