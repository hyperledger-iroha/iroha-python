# Copyright contributors to Hyperledger Iroha.
# SPDX-License-Identifier: Apache-2.0

"""Run with the Iroha 2 rc.1.5 disposable network configured in tests."""

from uuid import uuid4

from iroha2 import AssetType, Instruction


def create_certificate(client, owner):
    name = f"certificate{uuid4().hex}"
    domain = owner.split("@")[1]
    definition = f"{name}#{domain}"
    asset = f"{name}##{owner}"
    schema = {"issuer": "Museum", "fields": ["title", "year"]}
    record = {"title": "Winter", "year": 2024, "loaned": False}

    receipt = client.submit_executable_only_success(
        [
            Instruction.register_asset_definition(
                definition, AssetType.store(), metadata=schema
            ),
            Instruction.register_store_asset(asset, record),
        ],
        metadata={"purpose": "catalogue"},
    )
    print("Definition metadata", client.query_asset_definition(definition).metadata)
    print("Asset value", client.query_asset(asset).value)
    return definition, asset, receipt


if __name__ == "__main__":
    from tests import account_id, client

    create_certificate(client, account_id)
