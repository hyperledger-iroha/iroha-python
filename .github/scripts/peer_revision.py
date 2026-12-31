# Copyright contributors to Hyperledger Iroha.
# SPDX-License-Identifier: Apache-2.0

"""Select the exact Iroha 2 peer commit for a Python SDK build."""

import re
from pathlib import Path

import tomllib


def locked_revision(packages):
    """Require the SDK and all of its Iroha crates to share a single source."""
    sources = {
        pkg.get("source")
        for pkg in packages
        if pkg["name"] == "iroha" or pkg["name"].startswith("iroha_")
    }
    if len(sources) != 1 or not any(pkg["name"] == "iroha" for pkg in packages):
        raise ValueError("Expected one Iroha client source in Cargo.lock")

    match = re.fullmatch(
        r"git\+https://github\.com/hyperledger(?:-iroha)?/iroha\.git"
        r"\?branch=2\.\d+\.\d+-rc\.\d+#([0-9a-f]{40})",
        sources.pop() or "",
    )
    if not match:
        raise ValueError("Expected an Iroha 2 release branch and full commit hash")
    return match.group(1)


if __name__ == "__main__":
    with Path("Cargo.lock").open("rb") as lock:
        print(f"revision={locked_revision(tomllib.load(lock)['package'])}")
