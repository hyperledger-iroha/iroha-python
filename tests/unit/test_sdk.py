# Copyright contributors to Hyperledger Iroha.
# SPDX-License-Identifier: Apache-2.0

"""Exercise the installed extension without a live ledger."""

import json
from io import StringIO
from pathlib import Path
from runpy import run_path

import pytest
from iroha2 import (
    AccountId,
    Asset,
    AssetDefinitionId,
    AssetId,
    AssetType,
    Client,
    Instruction,
    Mintable,
    NewAssetDefinition,
)

from tests import account_id, api_url, chain_id, client, key_pair, password, web_login

ASSET_ID = AssetId(
    AssetDefinitionId("apple", "wonderland"),
    AccountId("wonderland", key_pair.public_key),
)
ASSET = f"apple##{account_id}"


def test_asset_definition_defaults():
    definition = NewAssetDefinition("apple#wonderland")
    assert repr(definition.type) == repr(AssetType.numeric_fractional(0))
    assert definition.mintable == Mintable.INFINITELY
    assert definition.logo is None
    assert definition.metadata == {}


@pytest.mark.parametrize(
    ("shorthand", "typed"),
    [
        ("q", AssetType.numeric_fractional(0)),
        ("Numeric", AssetType.numeric_unconstrained()),
        ("Numeric(2)", AssetType.numeric_fractional(2)),
        ("Store", AssetType.store()),
    ],
)
def test_asset_definition_keywords(shorthand, typed):
    key = AssetDefinitionId("apple", "wonderland")
    definition = NewAssetDefinition(key, value_type=shorthand, mintable=True)
    assert str(definition.id) == "apple#wonderland"
    assert repr(definition.type) == repr(typed)
    assert definition.mintable == Mintable.INFINITELY
    definition.mintable = False
    assert definition.mintable == Mintable.NOT
    assert repr(definition.type) == repr(typed)
    definition.mintable = Mintable.ONCE
    assert definition.mintable == Mintable.ONCE
    definition.type = "Numeric"
    assert repr(definition.type) == repr(AssetType.numeric_unconstrained())
    definition.type = typed
    assert repr(definition.type) == repr(typed)
    assert definition.mintable == Mintable.ONCE


def test_asset_definition_typed_arguments_and_logo():
    logo = "/ipfs/SomeFolder/SomeImage"
    definition = NewAssetDefinition(
        "apple#wonderland", AssetType.store(), Mintable.ONCE, logo, {"label": "fruit"}
    )
    assert definition.mintable == Mintable.ONCE
    assert definition.metadata == {"label": "fruit"}
    with pytest.raises(ValueError, match="IPFS"):
        definition.logo = "/invalid/root"
    assert definition.logo == logo
    definition.logo = None
    assert definition.logo is None


@pytest.mark.parametrize(
    ("keyword", "invalid", "error"),
    [
        ("value_type", "Numeric(-1)", ValueError),
        ("value_type", "Quantity", ValueError),
        ("value_type", False, TypeError),
        ("mintable", 1, TypeError),
        ("mintable", "false", TypeError),
        ("mintable", AssetType.store(), TypeError),
    ],
)
def test_invalid_asset_definition_options(keyword, invalid, error):
    for create in (NewAssetDefinition, Instruction.register_asset_definition):
        with pytest.raises(error, match=keyword):
            create("apple#wonderland", **{keyword: invalid})
    definition = NewAssetDefinition("apple#wonderland", "Numeric(2)", Mintable.ONCE)
    with pytest.raises(error, match=keyword):
        setattr(definition, "type" if keyword == "value_type" else keyword, invalid)
    assert definition.mintable == Mintable.ONCE
    assert repr(definition.type) == repr(AssetType.numeric_fractional(2))


def test_metadata_preserves_number_types_and_object_order_independence():
    values = {"numbers": {"z": [2**64 - 1, -(2**63)], "a": [4.0, 4]}}
    restored = Asset(ASSET_ID, values).value
    assert restored == values
    assert all(type(value) is int for value in restored["numbers"]["z"])
    assert [type(value) for value in restored["numbers"]["a"]] == [float, int]


def test_metadata_round_trip():
    data = {"label": "true", "tags": ["絵", False, None, {"value": 1.25}]}
    definition = NewAssetDefinition(
        "apple#wonderland", AssetType.store(), metadata=data
    )
    asset = Asset(ASSET_ID, data)
    assert str(ASSET_ID) == ASSET
    assert definition.metadata == asset.value == data
    data["tags"].clear()
    assert definition.metadata == asset.value
    assert asset.value["tags"][0] == "絵"
    asset.value = {"counter": 1}
    assert asset.value == {"counter": 1}
    asset.value = 42
    assert asset.value == 42
    assert NewAssetDefinition("apple#wonderland", AssetType.store()).metadata == {}


@pytest.mark.parametrize(
    "invalid",
    [
        {"": 0},
        {1: 0},
        {"nan": float("nan")},
        {"nested": {1: "non-string key"}},
        {"oversized": (2**200) + 1},
        {"unsigned": 2**64},
        {"signed": -(2**64)},
        {"nested": [{"large": 2**80}]},
        {"unsupported": object()},
    ],
)
def test_invalid_metadata(invalid):
    with pytest.raises((TypeError, ValueError)):
        Instruction.register_store_asset(ASSET, invalid)
    asset = Asset(ASSET_ID, {})
    with pytest.raises((TypeError, ValueError)):
        asset.value = invalid
    assert asset.value == {}


@pytest.mark.parametrize(
    "amount", [-1, -0.5, float("inf"), float("nan"), 2**96, 2**140]
)
def test_invalid_amount(amount):
    with pytest.raises(ValueError):
        Asset(ASSET_ID, amount)
    with pytest.raises(ValueError):
        Instruction.mint_asset(amount, ASSET)
    with pytest.raises(ValueError):
        Instruction.transfer(amount, ASSET, account_id)


@pytest.mark.parametrize(
    "submit", [client.submit_executable, client.submit_executable_only_success]
)
def test_submission_errors(submit):
    with pytest.raises(ValueError, match="Instruction"):
        submit([None])
    with pytest.raises(ValueError, match="At least one"):
        submit([])
    with pytest.raises(ValueError, match="metadata key"):
        submit(Instruction.register_domain("sample"), metadata={"": False})


@pytest.mark.parametrize(
    "method",
    [
        client.query_asset,
        client.query_asset_definition,
        client.query_domain,
        client.query_account,
        client.query_all_accounts_in_domain,
        client.query_all_assets_owned_by_account,
    ],
)
def test_invalid_ids_fail_before_query(method):
    with pytest.raises(ValueError, match="Invalid"):
        method("")


def test_load_client():
    tutorial = Path(__file__).resolve().parents[2] / "docs-recipes" / "6.transfer.py"
    config = {
        "account_id": account_id,
        "api_url": api_url,
        "chain_id": chain_id,
    }
    configured, sender = run_path(str(tutorial))["load_client"](
        StringIO(json.dumps(config)), key_pair, web_login, password
    )
    assert isinstance(configured, Client)
    assert sender == account_id
