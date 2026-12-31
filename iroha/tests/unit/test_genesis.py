"""Unit tests for iroha.genesis markdown rendering."""

import pytest
from google.protobuf import json_format

from iroha import genesis


def _genesis_json(*extra_commands):
    return {
        "block_v1": {
            "payload": {
                "transactions": [{
                    "payload": {
                        "reducedPayload": {
                            "commands": [
                                {"createRole": {
                                    "roleName": "user",
                                    "permissions": ["can_receive",
                                                    "can_transfer"]}},
                                {"createDomain": {
                                    "domainId": "test",
                                    "defaultRole": "user"}},
                                {"createRole": {
                                    "roleName": "admin",
                                    "permissions": ["can_create_account",
                                                    "can_transfer"]}},
                                {"createAccount": {
                                    "accountName": "admin",
                                    "domainId": "test"}},
                                {"appendRole": {
                                    "accountId": "admin@test",
                                    "roleName": "admin"}},
                                {"createAsset": {
                                    "assetName": "coin",
                                    "domainId": "test",
                                    "precision": 2}},
                                *extra_commands,
                            ]}}}]}}}


def test_genesis_markdown_tables():
    md = genesis.genesis_markdown_from_json(_genesis_json())

    assert "## Domains" in md
    assert "| test | user |" in md

    assert "## Assets" in md
    assert "| coin#test | 2 |" in md

    assert "## Roles" in md
    assert "can_create_account" in md
    assert "can_transfer" in md

    assert "## Accounts" in md
    assert ("| admin@test | user, admin | can_create_account, can_receive, "
            "can_transfer |") in md


@pytest.mark.parametrize("detached, remaining", [
    ("admin", "user | can_receive, can_transfer"),
    ("user", "admin | can_create_account, can_transfer"),
])
def test_detach_role_preserves_shared_permissions(detached, remaining):
    block = _genesis_json({"detachRole": {
        "accountId": "admin@test", "roleName": detached}})
    md = genesis.genesis_markdown_from_json(block)
    assert f"| admin@test | {remaining} |" in md


@pytest.mark.parametrize("permission, error", [
    ("unknown_permission", json_format.ParseError),
    (9999, ValueError),
])
def test_unknown_permission_is_rejected(permission, error):
    block = _genesis_json({"createRole": {
        "roleName": "other", "permissions": [permission]}})
    with pytest.raises(error):
        genesis.genesis_markdown_from_json(block)


def test_unknown_json_field_is_rejected():
    with pytest.raises(json_format.ParseError):
        genesis.genesis_markdown_from_json('{"block_v1":{"paylod":{}}}')


@pytest.mark.parametrize("block", [{}, {"block_v1": {}}])
def test_genesis_markdown_empty_block(block):
    md = genesis.genesis_markdown_from_json(block)
    assert "## Domains" in md
    assert "## Accounts" in md
