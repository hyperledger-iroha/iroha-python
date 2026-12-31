# Copyright contributors to Hyperledger Iroha.
# SPDX-License-Identifier: Apache-2.0

"""Check access control against the SDK's pinned RC1.5 wire format."""

import json
from pathlib import Path
from runpy import run_path

import pytest
from iroha2 import Instruction, Permission, SignedTransaction

from tests import account_id
from tests.unit.test_client import endpoint

# SCALE encodes short strings with a compact one-byte length prefix.
ACCOUNT = b"\x28wonderland\x00\x80" + bytes.fromhex(account_id.split("@")[0][6:])
ROLE = b"\x18clerk1"
TOKEN = ("CanRegisterAccount", '{"domain":"shop"}')
PERMISSION = b'\x48CanRegisterAccount\x44{"domain":"shop"}'


def test_signed_permission_instructions():
    # First byte selects Grant or Revoke, second selects the destination variant.
    # Register::Role contains the role ID, its permissions and the first grantee.
    instructions = [
        (
            Instruction.grant_permission(TOKEN, account_id),
            b"\x07\x00" + PERMISSION + ACCOUNT,
        ),
        (
            Instruction.revoke_permission(TOKEN, account_id),
            b"\x08\x00" + PERMISSION + ACCOUNT,
        ),
        (Instruction.grant_role("clerk1", account_id), b"\x07\x01" + ROLE + ACCOUNT),
        (Instruction.revoke_role("clerk1", account_id), b"\x08\x01" + ROLE + ACCOUNT),
        (
            Instruction.grant_role_permission(TOKEN, "clerk1"),
            b"\x07\x02" + PERMISSION + ROLE,
        ),
        (
            Instruction.revoke_role_permission(TOKEN, "clerk1"),
            b"\x08\x02" + PERMISSION + ROLE,
        ),
        (
            Instruction.register_role("clerk1", account_id, [TOKEN]),
            b"\x00\x05" + ROLE + b"\x04" + PERMISSION + ACCOUNT,
        ),
    ]
    with endpoint(b"") as (client, requests):
        for instruction, expected in instructions:
            client.submit_executable(instruction)
            method, path, body = requests[-1]
            assert (method, path) == ("POST", "/transaction")
            assert b"\x00\x04" + expected in body
            SignedTransaction.decode_hex(body.hex())
    assert len(requests) == len(instructions)


def test_direct_permissions_and_role_permissions_have_the_same_shape():
    # Iterable response with a one-column batch and no remaining rows or cursor.
    with endpoint(b"\x01\x04\x11\x04" + PERMISSION + bytes(9)) as (client, requests):
        (direct,) = client.query_all_permissions_of_account(account_id)
    (request,) = requests
    assert request[:2] == ("POST", "/query")
    # Start, FindPermissionsByAccountId, account, empty conjunction, default selector and parameters.
    assert request[2].endswith(
        ACCOUNT + b"\x01\x06" + ACCOUNT + b"\x02\x00\x04\x00" + bytes(11)
    )

    with endpoint(b"\x01\x04\x0f\x04" + ROLE + b"\x04" + PERMISSION + bytes(9)) as (
        client,
        _,
    ):
        (role,) = client.query_all_roles()
    assert role.role_id == "clerk1"
    (inherited,) = role.permissions
    for permission in (direct, inherited):
        assert isinstance(permission, Permission)
        assert (permission.name, permission.payload) == TOKEN
        assert json.loads(permission.payload) == {"domain": "shop"}


def test_direct_permissions_query_rejects_bad_ids_and_reports_peer_errors():
    with endpoint(b"unavailable", status=503) as (client, requests):
        with pytest.raises(ValueError):
            client.query_all_permissions_of_account("bad id")
        assert not requests
        with pytest.raises(
            RuntimeError, match="(?s)Account permission query failed.*503"
        ):
            client.query_all_permissions_of_account(account_id)


@pytest.mark.parametrize(
    "token",
    [("", "null"), ("Example", "{"), ("Example", "NaN"), ("Example", str(2**80 + 7))],
)
def test_invalid_permission_is_rejected_before_signing(token):
    with pytest.raises(ValueError):
        Instruction.grant_permission(token, account_id)
    with pytest.raises(ValueError):
        Instruction.register_role("clerk1", account_id, [token])


def test_payload_schema_is_left_to_the_executor():
    for value in [None, False, 5, "text", ["a", "b"], {"domain": "shop"}]:
        token = ("Example", json.dumps(value))
        assert isinstance(
            Instruction.revoke_role_permission(token, "clerk1"), Instruction
        )


def test_invalid_permission_destinations():
    with pytest.raises(ValueError):
        Instruction.revoke_role("clerk1", "bad id")
    with pytest.raises(ValueError):
        Instruction.revoke_permission(TOKEN, "bad id")
    with pytest.raises(ValueError):
        Instruction.grant_role_permission(TOKEN, "bad role")


def test_recipe_revokes_confirmed_grant_even_if_permission_query_fails():
    recipe = (
        Path(__file__).resolve().parents[2] / "docs-recipes" / "7.access-control.py"
    )
    temporary_grant = run_path(str(recipe))["temporary_grant"]

    with endpoint(b"") as (client, requests):

        class RecordingClient:
            # The HTTP fixture records signed transactions without a running peer.
            def submit_executable_only_success(self, instructions):
                return client.submit_executable(instructions)

            def query_all_permissions_of_account(self, recipient):
                raise RuntimeError("permission query failed")

        with pytest.raises(RuntimeError, match="permission query failed"):
            temporary_grant(RecordingClient(), account_id.split("@")[0])

    _, grant, revoke = requests
    token = b"\x48CanRegisterAccount"
    assert b"\x00\x04\x07\x00" + token in grant[2]
    assert b"\x00\x04\x08\x00" + token in revoke[2]
    assert grant[2].split(token)[1] == revoke[2].split(token)[1]
