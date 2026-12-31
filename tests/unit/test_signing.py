# Copyright contributors to Hyperledger Iroha.
# SPDX-License-Identifier: Apache-2.0

"""Use the public signing API and check the complete wire representation."""

from pathlib import Path
from runpy import run_path

import pytest
from iroha2 import Instruction, KeyPair, PublicKey, Signature, SignedTransaction, hash

from tests import account_id, chain_id, client, key_pair
from tests.unit.test_client import endpoint

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


def test_signature_bytes_match_signed_frame():
    encoded = run_path(str(EXAMPLES / "sign_tx.py"))["sign_registration"](
        client, "shop"
    )
    signed = SignedTransaction.decode_hex(encoded)
    assert signed.encode_hex() == encoded
    assert str(signed.authority()) == account_id
    assert signed.chain_id() == chain_id
    assert signed.metadata == {"purpose": "example"}
    signature = signed.signature()
    assert isinstance(signature, Signature)
    assert len(bytes(signature)) == 64
    # Version 1, SCALE compact length of 64, Ed25519 signature, then payload.
    assert bytes.fromhex(encoded).startswith(bytes.fromhex("010101") + bytes(signature))
    with pytest.raises(ValueError, match="decode transaction"):
        SignedTransaction.decode_hex(encoded + "00")


def test_build_is_offline_and_validates_before_signing():
    with endpoint(b"") as (local, requests):
        action = Instruction.register_domain("shop")
        signed = local.build_transaction([action], metadata={"note": [True, None]})
        assert signed.metadata == {"note": [True, None]}
        with pytest.raises(ValueError, match="At least one"):
            local.build_transaction([])
        with pytest.raises(ValueError, match="metadata key"):
            local.build_transaction(action, metadata={"": 1})
        assert not requests


def test_sign_email():
    sign = run_path(str(EXAMPLES / "sign_email.py"))["sign_email"]
    signature = sign("email@example.org", key_pair)
    assert isinstance(signature, bytes)
    assert signature == bytes(key_pair.sign(bytes(hash(b"email@example.org"))))
    assert signature != sign("other@example.org", key_pair)


def test_public_keys_compare_by_value():
    public = key_pair.public_key
    assert public == PublicKey.from_string(str(public))
    assert public != KeyPair.random().public_key
    assert public != str(public)


@pytest.mark.parametrize("name", ["sign_tx.py", "sign_email.py"])
def test_signing_example_as_script(name, capsys):
    run_path(str(EXAMPLES / name), run_name="__main__")
    assert capsys.readouterr().out.strip()
