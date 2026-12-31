# Copyright contributors to Hyperledger Iroha.
# SPDX-License-Identifier: Apache-2.0

"""Check RC1.5 multisig instructions inside signed SDK transactions."""

import json

import pytest
from iroha2 import Instruction, SignedTransaction

from tests import account_id
from tests.unit.test_access_control import ACCOUNT
from tests.unit.test_client import endpoint

# The CLI hashes SCALE Vec<InstructionBox>. One Unregister::Role("clerk1")
# has bytes 04 01 05 18 63 6c 65 72 6b 31, including the vector length.
EXPECTED_HASH = "8ac9c2738dd6bc52a0ef8791f65db2c504f256410e42671aac0cb3572e617a2f"


def test_hash_covers_the_ordered_list_and_accepts_a_single_instruction():
    first = Instruction.unregister_role("clerk1")
    second = Instruction.unregister_role("clerk2")
    identify = Instruction.multisig_instructions_hash
    assert identify(first).lower() == EXPECTED_HASH
    assert identify([first]) == identify(first)
    assert identify([first, second]) != identify([second, first])


@pytest.mark.parametrize("ttl", [None, 1, 60000, 2**64 - 1])
def test_proposal_and_approval_use_the_same_reviewed_instructions(ttl):
    action = Instruction.unregister_role("clerk1")
    kwargs = {} if ttl is None else {"transaction_ttl_ms": ttl}
    proposal = Instruction.multisig_propose(account_id, [action], **kwargs)
    approval = Instruction.multisig_approve(account_id, action)
    with endpoint(b"") as (client, requests):
        client.submit_executable(proposal)
        client.submit_executable(approval)

    payloads = []
    for method, path, body in requests:
        assert (method, path) == ("POST", "/transaction")
        SignedTransaction.decode_hex(body.hex())
        # Skip the signer and its 8-byte timestamp. Expect a single Custom instruction.
        # Its JSON string has a two-byte SCALE compact length in this fixture.
        executable = body.split(ACCOUNT, 1)[1][8:]
        assert executable[:3] == b"\x00\x04\x0d"
        payload = executable[3:]
        length = int.from_bytes(payload[:2], "little")
        assert length & 3 == 1
        payloads.append(json.loads(payload[2 : 2 + (length >> 2)]))

    assert payloads == [
        {
            "Propose": {
                "account": account_id,
                "instructions": [{"Unregister": {"Role": {"object": "clerk1"}}}],
                "transaction_ttl_ms": ttl,
            }
        },
        {
            "Approve": {
                "account": account_id,
                "instructions_hash": EXPECTED_HASH.upper(),
            }
        },
    ]


@pytest.mark.parametrize("actions", [[], ["bad"], None, EXPECTED_HASH])
def test_rejects_empty_or_unreviewed_actions(actions):
    with pytest.raises(ValueError):
        Instruction.multisig_propose(account_id, actions)
    with pytest.raises(ValueError):
        Instruction.multisig_approve(account_id, actions)
    with pytest.raises(ValueError):
        Instruction.multisig_instructions_hash(actions)


def test_multisig_account_must_be_an_account_id():
    action = Instruction.unregister_role("clerk1")
    with pytest.raises(ValueError):
        Instruction.multisig_propose("bad id", action)
    with pytest.raises(ValueError):
        Instruction.multisig_approve("bad id", action)


@pytest.mark.parametrize(
    "ttl,error",
    [
        (True, TypeError),
        (1.5, TypeError),
        (0, ValueError),
        (-1, OverflowError),
        (2**64, OverflowError),
    ],
)
def test_proposal_rejects_invalid_ttl(ttl, error):
    action = Instruction.unregister_role("clerk1")
    with pytest.raises(error):
        Instruction.multisig_propose(account_id, action, transaction_ttl_ms=ttl)
