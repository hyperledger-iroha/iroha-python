# Copyright contributors to Hyperledger Iroha.
# SPDX-License-Identifier: Apache-2.0

"""Check how the SDK CI selects its matching daemon."""

import runpy
import subprocess
import sys
from pathlib import Path

import pytest

tomllib = pytest.importorskip("tomllib")
ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / ".github/scripts/peer_revision.py"
locked_revision = runpy.run_path(str(SCRIPT))["locked_revision"]
SOURCE = "git+https://github.com/hyperledger/iroha.git?branch=2.0.0-rc.1#"


def test_ci_matches_actual_client_revision():
    packages = tomllib.loads((ROOT / "Cargo.lock").read_text())["package"]
    client = next(p for p in packages if p["name"] == "iroha")
    revision = client["source"].split("#")[1]
    output = subprocess.check_output([sys.executable, SCRIPT], cwd=ROOT, text=True)
    assert output == f"revision={revision}\n"


def test_mixed_iroha_revisions_are_rejected():
    with pytest.raises(ValueError, match="one Iroha client source"):
        locked_revision(
            [
                {"name": "iroha", "source": SOURCE + "a" * 40},
                {"name": "iroha_data_model", "source": SOURCE + "b" * 40},
            ]
        )


@pytest.mark.parametrize(
    "source",
    [None, SOURCE + "123", SOURCE.replace("2.0.0-rc.1", "main") + "a" * 40],
)
def test_unpinned_or_unrelated_source_is_rejected(source):
    with pytest.raises(ValueError, match="Iroha 2 release branch"):
        locked_revision([{"name": "iroha", "source": source}])
