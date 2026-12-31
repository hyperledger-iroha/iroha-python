# Copyright contributors to Hyperledger Iroha.
# SPDX-License-Identifier: Apache-2.0

"""Check registration examples against the installed SDK without a peer."""

from pathlib import Path
from runpy import run_path
from unittest.mock import Mock

import pytest
from iroha2 import Client, Instruction

from tests import account_id

RECIPES = Path(__file__).resolve().parents[2] / "docs-recipes"


@pytest.mark.parametrize(
    "script, function, arguments, query, target",
    [
        (
            "3.register-domain",
            "register_domain",
            (),
            "query_all_domains",
            "looking_glass",
        ),
        (
            "4.register-account",
            "register_account",
            (account_id.split("@")[0],),
            "query_all_accounts_in_domain",
            account_id,
        ),
        (
            "5.register-and-mint",
            "register_and_mint",
            (account_id,),
            "query_all_assets_owned_by_account",
            f"time##{account_id}",
        ),
    ],
)
def test_registration_checks_once_and_propagates_confirmation_errors(
    script, function, arguments, query, target
):
    recipe = run_path(str(RECIPES / f"{script}.py"))[function]
    client = Mock(spec=Client)
    lookup = getattr(client, query)
    lookup.side_effect = [[target], [], []]
    submit = client.submit_executable_only_success
    submit.side_effect = ["receipt", RuntimeError("rejected")]

    assert recipe(client, *arguments) is None
    submit.assert_not_called()
    assert recipe(client, *arguments) == "receipt"
    instructions = submit.call_args[0][0]
    if function == "register_and_mint":
        assert len(instructions) == 2
        assert all(isinstance(item, Instruction) for item in instructions)
    else:
        assert isinstance(instructions, Instruction)
    with pytest.raises(RuntimeError, match="rejected"):
        recipe(client, *arguments)
    assert lookup.call_count == 3
    assert submit.call_count == 2
    client.submit_executable.assert_not_called()
