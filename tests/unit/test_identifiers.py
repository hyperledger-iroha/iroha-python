# Copyright contributors to Hyperledger Iroha.
# SPDX-License-Identifier: Apache-2.0

"""Verify that the SDK accepts native IDs wherever it accepts ID strings."""

import pytest
from iroha2 import (
    AccountId,
    Asset,
    AssetDefinitionId,
    AssetId,
    AssetType,
    Client,
    DomainId,
    Instruction,
    NewAssetDefinition,
)

from tests import account_id, api_url, chain_id, key_pair, password, web_login
from tests.unit.test_client import endpoint

OWNER = AccountId("wonderland", key_pair.public_key)
DOMAIN = DomainId("wonderland")
DEFINITION = AssetDefinitionId("apple", "wonderland")
HOLDING = AssetId(DEFINITION, OWNER)


@pytest.mark.parametrize("identifier", [OWNER, DOMAIN, DEFINITION, HOLDING])
def test_id_round_trip(identifier):
    parse = type(identifier).from_string
    assert parse(str(identifier)) == identifier
    assert str(identifier) != identifier
    with pytest.raises(ValueError, match="Invalid"):
        parse("")
    with pytest.raises(TypeError):
        hash(identifier)  # IDs can be edited.


def test_mutating_an_id_does_not_change_other_records():
    definition = NewAssetDefinition(DEFINITION)
    old_id = definition.id
    definition.id = "pear#wonderland"
    assert definition.id != old_id
    definition.id = old_id
    assert definition.id == DEFINITION
    assert definition.type == AssetType.numeric_fractional(0)
    assert definition.type != AssetType.store()
    assert AssetId(str(DEFINITION), account_id) == HOLDING
    asset = Asset(str(HOLDING), 10)
    assert asset.id == HOLDING
    asset.id = f"pear##{account_id}"
    assert asset.id != HOLDING
    with pytest.raises(TypeError):
        asset.id = DEFINITION
    assert asset.id.definition_id.name == "pear"
    asset.id = HOLDING
    assert asset.id.account_id == OWNER


def test_client_accepts_typed_authority():
    client = Client.create(key_pair, OWNER, web_login, password, api_url, chain_id)
    assert (
        client.build_transaction(Instruction.register_domain(DOMAIN)).authority()
        == OWNER
    )


def test_native_and_text_ids_build_identical_instructions():
    def batch(owner, domain, definition, holding):
        token = ("CanRegisterAccount", '{"domain":"wonderland"}')
        action = Instruction.register_domain(domain)
        return [
            action,
            Instruction.register_account(owner),
            Instruction.register_asset_definition(definition),
            Instruction.mint_asset(3, holding),
            Instruction.transfer(1, holding, owner),
            Instruction.register_store_asset(holding, {"title": "Apple"}),
            Instruction.register_role("reader", owner, [token]),
            Instruction.grant_role("reader", owner),
            Instruction.revoke_role("reader", owner),
            Instruction.grant_permission(token, owner),
            Instruction.revoke_permission(token, owner),
            Instruction.multisig_propose(owner, action),
            Instruction.multisig_approve(owner, action),
        ]

    identify = Instruction.multisig_instructions_hash
    ids = (OWNER, DOMAIN, DEFINITION, HOLDING)
    assert identify(batch(*ids)) == identify(batch(*map(str, ids)))


@pytest.mark.parametrize(
    "method,identifier",
    [
        ("query_account", OWNER),
        ("query_domain", DOMAIN),
        ("query_asset", HOLDING),
        ("query_asset_definition", DEFINITION),
        ("query_all_accounts_in_domain", DOMAIN),
        ("query_all_assets_owned_by_account", OWNER),
        ("query_all_permissions_of_account", OWNER),
        ("query_all_roles_of_account", OWNER),
        ("query_all_transactions_by_account", OWNER),
    ],
)
def test_query_id_wire_equivalence(method, identifier):
    with endpoint(b"unavailable", status=503) as (client, requests):
        query = getattr(client, method)
        with pytest.raises(TypeError):
            query(object())
        with pytest.raises(ValueError, match="Invalid"):
            query("")
        for value in [identifier, str(identifier)]:
            with pytest.raises(RuntimeError, match="503"):
                query(value)
    first, second = requests
    assert first == second


@pytest.mark.parametrize(
    "method,args",
    [
        ("query_all_domains", ()),
        ("query_all_accounts", ()),
        ("query_all_asset_definitions", ()),
        ("query_all_block_headers", ()),
        ("query_all_role_ids", ()),
        ("query_all_transactions", ()),
        ("query_transaction_by_hash", (bytes(32),)),
    ],
)
def test_peer_errors_reach_the_caller_while_other_python_threads_run(method, args):
    # This Python server needs the GIL to reply to the extension's HTTP request.
    with endpoint(b"unavailable", status=503) as (client, requests):
        query = getattr(client, method)
        with pytest.raises(RuntimeError, match="(?s)query failed.*503"):
            query(*args)
    assert len(requests) == 1
