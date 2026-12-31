# Copyright contributors to Hyperledger Iroha.
# SPDX-License-Identifier: Apache-2.0

"""Verify exact RC1.5 numeric amounts on assets and signed instructions."""

from decimal import Decimal, localcontext

import pytest
from iroha2 import Asset, Instruction, SignedTransaction

from tests import account_id
from tests.unit.test_access_control import ACCOUNT
from tests.unit.test_client import endpoint
from tests.unit.test_sdk import ASSET, ASSET_ID

# RC1.5 AssetId encodes the owner followed by the definition domain and name.
ENCODED_ID = ACCOUNT + b"\x28wonderland\x14apple"


@pytest.mark.parametrize(
    "text,encoded",
    [
        ("1.2300", bytes.fromhex("31 c0 10")),
        ("9007199254740993", bytes.fromhex("0f 01 00 00 00 00 00 20 00")),
        ("1e-28", bytes.fromhex("04 70")),
        ("1e+3", bytes.fromhex("a1 0f 00")),
        (str(2**96 - 1), b"\x23" + b"\xff" * 12 + b"\x00"),
    ],
)
def test_decimal_amount_survives_signing(text, encoded):
    amount = Decimal(text)
    # Python's current context must never round a coefficient before signing.
    with localcontext() as context, endpoint(b"") as (client, requests):
        context.prec = 3
        asset = Asset(ASSET_ID, amount)
        expected = Decimal(1000) if text == "1e+3" else amount
        assert asset.value.as_tuple() == expected.as_tuple()
        client.submit_executable(Instruction.mint_asset(amount, ASSET))
        client.submit_executable(Instruction.transfer(amount, ASSET, account_id))

    # The numeric field holds the compact SCALE mantissa followed by the scale.
    mint, transfer = requests
    for (_, _, body), instruction in [
        (mint, b"\x02\x00" + encoded + ENCODED_ID),
        (transfer, b"\x04\x02\x00" + ENCODED_ID + encoded + ACCOUNT),
    ]:
        SignedTransaction.decode_hex(body.hex())
        # Skip the transaction authority and its eight-byte creation timestamp.
        executable = body.split(ACCOUNT, 1)[1][8:]
        assert executable.startswith(b"\x00\x04" + instruction)


@pytest.mark.parametrize(
    "value,expected",
    [
        (42, "42"),
        (1.25, "1.25"),
        (Decimal("-0.00"), "0.00"),
        (Decimal("0E+999999999"), "0"),
        (Decimal("7E+28"), "70000000000000000000000000000"),
        (Decimal("0.1234567890123456789012345678"), "0.1234567890123456789012345678"),
    ],
)
def test_amount_assignment(value, expected):
    asset = Asset(ASSET_ID, 0)
    asset.value = value
    assert asset.value.as_tuple() == Decimal(expected).as_tuple()


@pytest.mark.parametrize(
    "amount",
    [
        True,
        False,
        Decimal("-1e-28"),
        Decimal("NaN"),
        Decimal("sNaN"),
        Decimal("Infinity"),
        Decimal("-Infinity"),
        Decimal(2**96),
        Decimal("8E+28"),
        Decimal("1E-29"),
        Decimal("1E+999999999"),
        Decimal("1E-999999999"),
        Decimal("9" * 100),
    ],
)
def test_amount_rejected_before_signing_or_assignment(amount):
    error = TypeError if isinstance(amount, bool) else ValueError
    with pytest.raises(error):
        Asset(ASSET_ID, amount)
    asset = Asset(ASSET_ID, 42)
    with pytest.raises(error):
        asset.value = amount
    assert asset.value == 42
    with pytest.raises(error):
        Instruction.mint_asset(amount, ASSET)
    with pytest.raises(error):
        Instruction.transfer(amount, ASSET, account_id)
