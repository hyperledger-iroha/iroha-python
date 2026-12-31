<!--
Copyright contributors to Hyperledger Iroha.
SPDX-License-Identifier: CC-BY-4.0
-->

# Benchmark a disposable Iroha 2 network

Install the [SDK and test dependencies](../README.md#build-and-install-the-sdk)
and start the [integration network](../README.md#run-integration-tests).
The script uses the public test account and Torii at `127.0.0.1:8080`.
Every operation writes fresh objects to the ledger. Discard the test network
afterwards.

From the repository root, submit ten transactions and print a JSON report.

```sh
python -m benchmarks.load oneshot -o TransferAsset --count 10 --tps 2
```

For a longer run, alternate two operations at a combined target of four
submissions per second. This example submits 100 transactions in 50 rounds.

```sh
python -m benchmarks.load daemon -o RegisterAccount -o MintAsset \
    --count 50 --tps 4 --workers 8
```

During the run, use `curl http://127.0.0.1:8084/` in another terminal for
a live report. Use `--port` to change this loopback status port. Both modes
wait for confirmations, print the final report and exit after the requested
rounds. Slow confirmations reduce the rate once all workers are busy. The
defaults are one round, two submissions per second and four workers.

## Workloads

These operations follow the [Rust longevity workload](https://github.com/soramitsu/iroha2-longevity-load-rs).
Each transaction includes all setup instructions it needs.

| Operation | Action |
| --- | --- |
| `RegisterDomain`, `RegisterAccount` | Register a fresh domain or a new account in `wonderland`. |
| `RegisterAssetQuantity`, `RegisterAssetBigQuantity`, `RegisterAssetFixed` | Register a numeric definition and mint 42, 2⁶⁴ + 1, or 1.25 units. |
| `RegisterAssetStore` | Register a Store definition and an asset with sample metadata. |
| `MintAsset` | Create a recipient and a definition, then mint one unit for the recipient. |
| `TransferAsset` | Create a recipient and a definition, mint five units and transfer one. |

`committed_tps` divides this run's confirmed commits by elapsed seconds.
`mean_confirmation_ms` measures the average SDK call duration for confirmed
transactions, including signing. `unconfirmed` covers submission errors,
rejections and timeouts. `unconfirmed_by_operation` breaks these down by
workload. A timed-out transaction may still commit. The script
never retries and exits with status 1 if any transaction was unconfirmed.
