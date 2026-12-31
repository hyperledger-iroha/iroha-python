# Copyright contributors to Hyperledger Iroha.
# SPDX-License-Identifier: Apache-2.0

"""Smoke-test all workload transactions on the disposable integration network."""

import json

from benchmarks import load


def test_load_operations_commit(capsys):
    args = ["oneshot", "--count", "1", "--tps", "10"]
    for operation in load.OPERATIONS:
        args.extend(["--operation", operation])
    assert load.main(args) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["attempted"] == report["committed"] == len(load.OPERATIONS)
    assert report["in_flight"] == report["unconfirmed"] == 0
