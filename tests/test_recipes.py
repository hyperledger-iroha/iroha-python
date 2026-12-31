# Copyright contributors to Hyperledger Iroha.
# SPDX-License-Identifier: Apache-2.0

"""Exercise the documented examples on the disposable integration network."""

import json
from pathlib import Path
from runpy import run_path
from uuid import uuid4

from iroha2 import KeyPair

from tests import account_id, client

RECIPES = Path(__file__).resolve().parents[1] / "docs-recipes"


def test_registration_recipes_can_be_repeated():
    domain = f"shop{uuid4().hex}"
    public_key = KeyPair.random().public_key
    owner = f"{public_key}@{domain}"
    asset = f"time##{owner}"
    register_domain = run_path(str(RECIPES / "3.register-domain.py"))["register_domain"]
    register_account = run_path(str(RECIPES / "4.register-account.py"))[
        "register_account"
    ]
    register_and_mint = run_path(str(RECIPES / "5.register-and-mint.py"))[
        "register_and_mint"
    ]

    assert register_domain(client, domain)
    assert register_account(client, public_key, domain)
    assert register_and_mint(client, owner)
    assert asset in client.query_all_assets()
    assert client.query_all_assets_owned_by_account(owner) == [asset]

    assert register_domain(client, domain) is None
    assert register_account(client, public_key, domain) is None
    assert register_and_mint(client, owner) is None
    assert client.query_asset(asset).value == 5


def test_asset_metadata_recipe():
    recipe = run_path(str(RECIPES / "5.1.asset-metadata.py"))
    definition, asset, receipt = recipe["create_certificate"](client, account_id)
    assert client.query_asset_definition(definition).metadata == {
        "issuer": "Museum",
        "fields": ["title", "year"],
    }
    assert client.query_asset(asset).value == {
        "title": "Winter",
        "year": 2024,
        "loaned": False,
    }
    transaction = client.query_transaction_by_hash(bytes.fromhex(receipt))
    assert transaction.value.metadata == {"purpose": "catalogue"}


def test_transfer_recipe():
    recipe = run_path(str(RECIPES / "6.transfer.py"))
    source, destination = recipe["transfer"](
        client, account_id, KeyPair.random().public_key
    )
    recipient = destination.split("##")[1]
    domain = recipient.split("@")[1]
    assert domain in client.query_all_domains()
    assert client.query_domain(domain).metadata == {"category": "shop"}
    assert client.query_account(recipient).metadata == {"role": "customer"}
    assert recipient in client.query_all_accounts_in_domain(domain)
    assert client.query_asset(source).value == 3
    assert client.query_asset(destination).value == 2
    assert {source, destination}.issubset(client.query_all_assets())
    assert client.query_all_assets_owned_by_account(recipient) == [destination]
    assert source in client.query_all_assets_owned_by_account(account_id)


def test_temporary_grant_recipe():
    recipe = run_path(str(RECIPES / "7.access-control.py"))
    recipient, granted, remaining = recipe["temporary_grant"](
        client, KeyPair.random().public_key
    )
    (permission,) = granted
    assert permission.name == "CanRegisterAccount"
    assert json.loads(permission.payload) == {"domain": recipient.split("@")[1]}
    assert remaining == []
