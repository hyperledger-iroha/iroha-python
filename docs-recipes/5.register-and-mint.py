# Copyright contributors to Hyperledger Iroha.
# SPDX-License-Identifier: Apache-2.0

"""Create a numeric asset and mint five units on the disposable Iroha 2 network."""

from iroha2 import Instruction


def register_and_mint(client, owner, name="time"):
    domain = owner.split("@")[1]
    definition = f"{name}#{domain}"
    asset = f"{name}##{owner}"
    if asset in client.query_all_assets_owned_by_account(owner):
        print("Asset already exists", asset)
        return None

    # Register and mint together so a conflicting definition cannot receive a mint.
    return client.submit_executable_only_success(
        [
            Instruction.register_asset_definition(definition, value_type="q"),
            Instruction.mint_asset(5, asset),
        ]
    )


if __name__ == "__main__":
    from tests import account_id, client

    register_and_mint(client, account_id)
    print("Assets", client.query_all_assets_owned_by_account(account_id))
