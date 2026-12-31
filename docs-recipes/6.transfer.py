# Copyright contributors to Hyperledger Iroha.
# SPDX-License-Identifier: Apache-2.0

"""Register a domain and an account, mint five units and transfer two."""

import json
from uuid import uuid4

from iroha2 import AssetType, Client, Instruction, KeyPair


def load_client(config_file, key_pair, web_login, password):
    """Load non-secret client settings from JSON and inject a runtime key pair."""
    settings = json.load(config_file)
    return Client.create(
        key_pair=key_pair, web_login=web_login, password=password, **settings
    ), settings["account_id"]


def transfer(client, sender, recipient_key):
    domain = f"shop{uuid4().hex}"
    recipient = f"{recipient_key}@{domain}"
    definition = f"credit#{domain}"
    source = f"{definition}#{sender}"
    destination = f"credit##{recipient}"

    # The sender owns the new domain and the definition.
    client.submit_executable_only_success(
        [
            Instruction.register_domain(domain, metadata={"category": "shop"}),
            Instruction.register_account(recipient, metadata={"role": "customer"}),
            Instruction.register_asset_definition(
                definition, AssetType.numeric_fractional(0)
            ),
            Instruction.mint_asset(5, source),
        ]
    )
    receipt = client.submit_executable_only_success(
        Instruction.transfer(2, source, recipient)
    )
    print("Transaction", receipt)
    print("Domains", client.query_all_domains())
    print("Accounts", client.query_all_accounts_in_domain(domain))
    print("Assets", client.query_all_assets_owned_by_account(recipient))
    return source, destination


if __name__ == "__main__":
    from tests import account_id, client

    # Only use a disposable recipient on the local example network.
    transfer(client, account_id, KeyPair.random().public_key)
