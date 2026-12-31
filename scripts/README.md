# Iroha 1 protobuf tools

The package includes generated Python modules. To build a wheel from the
`iroha1-main` checkout, run these commands from the repository root with
Python 3.10 or newer.

```bash
python -m pip install build
python -m build --wheel
```

To regenerate the modules from the checked-in `schema/*.proto` files,
install the pinned compiler and run the offline checks.

```bash
python -m pip install -r dev-requirements.txt
python scripts/compile-proto.py
python -m pytest scripts/test_schema.py
```

To restore the schema from the [Iroha 1.6.0 release](https://github.com/hyperledger-iroha/iroha/tree/1.6.0/shared_model/schema),
run `python scripts/download-schema.py` before compiling. This overwrites
local edits in `schema/`. Review the changes in `schema/` and `iroha/` together.
