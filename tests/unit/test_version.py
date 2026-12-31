# Copyright contributors to Hyperledger Iroha.
# SPDX-License-Identifier: Apache-2.0

"""Fail before publication if the SDK, distribution or peer versions drift."""

import os
import re
import sys
from importlib.metadata import version
from pathlib import Path

import pytest

if sys.version_info < (3, 11):
    tomllib = pytest.importorskip("tomli")
else:
    import tomllib

ROOT = Path(__file__).resolve().parents[2]


def test_wheel_matches_locked_peer():
    packages = tomllib.loads((ROOT / "Cargo.lock").read_text())["package"]
    peer = next(pkg for pkg in packages if pkg["name"] == "iroha")
    sdk = next(pkg for pkg in packages if pkg["name"] == "iroha-python")
    # The last component is an incremental release of the same Iroha RC.
    release, rc, post = re.fullmatch(
        r"(\d+\.\d+\.\d+)-rc\.(\d+)\.(\d+)", peer["version"]
    ).groups()
    expected = f"{release}rc{rc}.post{post}"
    assert sdk["version"] == f"{release}-rc.{rc}.post.{post}"
    assert version("iroha2") == expected
    assert (
        tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["poetry"][
            "version"
        ]
        == expected
    )
    workflow = (ROOT / ".github/workflows/pr-pytests.yml").read_text()
    assert f"IROHA_BRANCH: v{peer['version']}" in workflow
    if os.getenv("GITHUB_REF_TYPE") == "tag":
        assert os.environ["GITHUB_REF_NAME"] == f"v{peer['version']}"


def test_wheel_contains_project_license():
    from importlib.metadata import distribution

    sdk = distribution("iroha2")
    assert sdk.metadata["Author"] == "Hyperledger Iroha Contributors"
    assert (
        sdk.metadata.get("License-Expression") or sdk.metadata["License"]
    ) == "Apache-2.0"
    licenses = [path for path in sdk.files if path.name == "LICENSE"]
    assert any(
        path.read_binary() == (ROOT / "LICENSE").read_bytes() for path in licenses
    )
