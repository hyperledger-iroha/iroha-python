# Copyright contributors to Hyperledger Iroha.
# SPDX-License-Identifier: Apache-2.0

"""Check workload generation, pacing and local reporting without a peer."""

import json
from contextlib import contextmanager
from threading import Barrier
from unittest.mock import Mock
from urllib.request import urlopen

import pytest
from iroha2 import Client, SignedTransaction

import tests
from benchmarks import load
from tests.unit.test_client import endpoint


def test_workload_transactions_sign_and_decode():
    sizes = {
        "RegisterAccount": 1,
        "RegisterDomain": 1,
        "RegisterAssetQuantity": 2,
        "RegisterAssetBigQuantity": 2,
        "RegisterAssetFixed": 2,
        "RegisterAssetStore": 2,
        "MintAsset": 3,
        "TransferAsset": 4,
    }
    assert sizes.keys() == set(load.OPERATIONS)
    with endpoint(b"") as (client, requests):
        for operation, size in sizes.items():
            batch = load.instructions(operation, tests.account_id)
            assert len(batch) == size
            client.submit_executable(batch)
    assert len(requests) == len(sizes)
    for method, path, body in requests:
        assert (method, path) == ("POST", "/transaction")
        SignedTransaction.decode_hex(body.hex())


def test_round_robin_pacing_and_unconfirmed_transaction(monkeypatch, capsys):
    now = 0.0
    starts = []

    def advance(seconds):
        nonlocal now
        now += seconds

    def confirm(batch):
        starts.append((now, len(batch)))
        if len(starts) == 1:
            advance(1)
            raise RuntimeError("timeout")
        advance(0.25)

    client = Mock(spec=Client)
    client.submit_executable_only_success.side_effect = confirm
    monkeypatch.setattr(tests, "client", client)
    monkeypatch.setattr(load, "monotonic", lambda: now)
    monkeypatch.setattr(load, "sleep", advance)
    code = load.main(
        [
            "oneshot",
            "-o",
            "RegisterDomain",
            "-o",
            "TransferAsset",
            "--count",
            "2",
            "--workers",
            "1",
            "--tps",
            "2",
        ]
    )
    assert code == 1
    # The first timeout must neither be retried nor cause a catch-up burst.
    assert starts == [(0, 1), (1, 4), (1.5, 1), (2, 4)]
    assert json.loads(capsys.readouterr().out) == {
        "attempted": 4,
        "committed": 3,
        "unconfirmed": 1,
        "unconfirmed_by_operation": {"RegisterDomain": 1},
        "in_flight": 0,
        "elapsed_seconds": 2.25,
        "committed_tps": 3 / 2.25,
        "mean_confirmation_ms": 250,
    }


def test_workers_overlap_confirmations(monkeypatch, capsys):
    pair = Barrier(2)
    client = Mock(spec=Client)
    client.submit_executable_only_success.side_effect = lambda batch: pair.wait(
        timeout=2
    )
    monkeypatch.setattr(tests, "client", client)
    assert (
        load.main(
            [
                "oneshot",
                "-o",
                "MintAsset",
                "-c",
                "4",
                "--workers",
                "2",
                "--tps",
                "1000",
            ]
        )
        == 0
    )
    result = json.loads(capsys.readouterr().out)
    assert result["attempted"] == result["committed"] == 4
    assert result["unconfirmed_by_operation"] == {}


def test_daemon_reports_in_flight_then_stops(monkeypatch, capsys):
    serve = load.serve_status
    client = Mock(spec=Client)

    @contextmanager
    def ephemeral_status(status, port):
        assert port == 8084
        with serve(status, 0) as assigned:

            def confirm(batch):
                with urlopen(f"http://127.0.0.1:{assigned}/", timeout=2) as response:
                    current = json.load(response)
                assert current["attempted"] == current["in_flight"] == 1
                assert current["committed"] == 0
                assert current["mean_confirmation_ms"] is None

            client.submit_executable_only_success.side_effect = confirm
            yield

    monkeypatch.setattr(load, "serve_status", ephemeral_status)
    monkeypatch.setattr(tests, "client", client)
    assert load.main(["daemon", "-o", "RegisterAccount"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["committed"] == 1
    assert result["in_flight"] == 0


def test_refuses_other_networks(monkeypatch):
    client = Mock(spec=Client)
    monkeypatch.setattr(tests, "api_url", "https://example.com")
    monkeypatch.setattr(tests, "client", client)
    with pytest.raises(SystemExit) as error:
        load.main(["oneshot", "-o", "RegisterDomain"])
    assert error.value.code == 2
    client.submit_executable_only_success.assert_not_called()


@pytest.mark.parametrize(
    "option, value",
    [
        ("--count", "0"),
        ("--count", "10001"),
        ("--workers", "0"),
        ("--workers", "33"),
        ("--tps", "0"),
        ("--tps", "nan"),
        ("--tps", "inf"),
        ("--port", "65536"),
        ("--operation", "BadOperation"),
    ],
)
def test_invalid_run_never_submits(monkeypatch, option, value):
    client = Mock(spec=Client)
    monkeypatch.setattr(tests, "client", client)
    with pytest.raises(SystemExit) as error:
        load.main(["oneshot", "-o", "RegisterDomain", option, value])
    assert error.value.code == 2
    client.submit_executable_only_success.assert_not_called()
