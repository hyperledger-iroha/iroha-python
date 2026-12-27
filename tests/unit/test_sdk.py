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
    NewAssetDefinition,
)

from tests import account_id, api_url, chain_id, client, key_pair, password, web_login

ASSET_ID = AssetId(
    AssetDefinitionId("apple", "wonderland"),
    AccountId("wonderland", key_pair.public_key),
)
ASSET = f"apple##{account_id}"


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
