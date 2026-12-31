# Iroha python

Python library for Hyperledger Iroha 2.

## Build and install the SDK

This checkout targets Iroha **2.0.0-rc.1.5**. Its Python distribution is
`iroha2` version `2.0.0rc1.post5`. Build with the checked-in `Cargo.lock` so
all Iroha crates use the same revision.

From the repository root, with Python 3.12 and a rustup installation of
Rust 1.88.0, run the following in a POSIX shell.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install 'maturin>=1.7,<2' pytest faker allure-pytest
out="$(mktemp -d)"
RUSTUP_TOOLCHAIN=1.88.0 maturin build --locked --interpreter python --out "$out"
python -m pip install "$out"/iroha2-*.whl
python -c 'from importlib.metadata import version; import iroha2; print(version("iroha2"))'
python -m pytest tests/unit
```

Using a fresh output directory selects the wheel for your interpreter and
platform. The unit tests use a local HTTP fixture and need no running peer.
See the [Python recipes](docs-recipes/README.md) for client configuration,
asset transfers, metadata, [access control](docs-recipes/README.md#inspect-and-revoke-permissions)
and [multisignature proposals](docs-recipes/README.md#multisignature-accounts).

## List asset IDs

`client.query_all_assets()` and `client.query_all_assets_owned_by_account(account_id)`
ask Torii for IDs only. The second method filters by the full account ID on
the peer. Both handle assets whose definition and owner belong to different
domains. The [wire test](tests/unit/test_client.py) also covers these two
queries against the RC2 data model at `4672d14d5`.

Use the matching RC1.5 peer for full records and transactions, including the
register-and-mint recipe. RC2 changed the asset value and registration
formats and removed Store assets.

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

## Run integration tests

Use a disposable Iroha 2.0.0-rc.1.5 network with the default test genesis
and Torii at `http://127.0.0.1:8080/`. The [test account](tests/__init__.py)
is public. The [CI workflow](.github/workflows/pr-pytests.yml) shows how to
build the matching peer and start the test network. The peer build uses
its own pinned Rust toolchain.

With the virtual environment above active, run the full suite from this
repository's root.

```sh
python -m pytest tests/
```

## Try the load script

The [benchmark guide](benchmarks/README.md) covers eight operations, rate
limits, concurrent submissions and a local status endpoint. Run it only on
the disposable test network. Each operation writes to the ledger.

## Check upstream changes

The weekly [development check](.github/workflows/upstream.yml) and
`dispatch-event` builds update the lockfile in the runner and test the wheel
against the corresponding Iroha 2 commit. Successful runs retain that wheel
and lockfile for seven days. To notify maintainers of a failure, set the
repository variable `IROHA_MAINTAINERS` to space-separated GitHub handles
including the `@` prefix. The workflow opens one issue per unresolved failure.
Only the [release workflow](.github/workflows/main.yml) publishes to PyPI.
It requires a matching `v2` release tag and a passing test suite.
