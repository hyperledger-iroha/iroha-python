<!--
Copyright contributors to Hyperledger Iroha.
SPDX-License-Identifier: CC-BY-4.0
-->

# Iroha 1 transactions and streams

## Check a transfer after a disconnect

A gRPC `UNAVAILABLE` error such as `Transport closed` can occur after Torii
has received the transaction. Save its hash before submitting it. Once
the connection recovers, use that hash to check the outcome.

The following function takes a signed transaction and a connected
`IrohaGrpc` client. It submits once, then reads statuses. If the connection
drops or the deadline expires it makes one read with a fresh ten-second
deadline. The read can also fail, in which case the error propagates.

```python
import grpc
from iroha import IrohaCrypto

def submit_and_watch(net, tx):
    tx_hash = IrohaCrypto.hash(tx).hex()
    print('Transaction hash', tx_hash, flush=True)
    try:
        net.send_tx(tx, timeout=10)
        for status in net.tx_hash_status_stream(tx_hash, timeout=30):
            print(status)
    except grpc.RpcError as error:
        if error.code() not in (grpc.StatusCode.UNAVAILABLE,
                                grpc.StatusCode.DEADLINE_EXCEEDED):
            raise
        print(net.tx_hash_status(tx_hash, timeout=10, wait_for_ready=True))
```

`wait_for_ready=True` lets gRPC wait for a connection within the deadline.
The result reports the peer's current status. It cannot reconstruct missed
events. Only `COMMITTED` confirms success. In particular, `NOT_RECEIVED`
leaves the outcome uncertain. Check again before considering a new transfer.
For repeated disconnects check the Torii address, TLS settings and server
or proxy logs.

## Stop a block stream

A stream deadline covers the entire RPC. To stop after receiving one
message, close the generator explicitly. This also works for transaction
status streams.

```python
from contextlib import closing

def next_block(net, signed_blocks_query):
    with closing(net.send_blocks_stream_query(signed_blocks_query)) as stream:
        response = next(stream)
        if response.HasField('block_error_response'):
            raise RuntimeError(response.block_error_response.message)
        return response.block_response.block
```

For a worker waiting for blocks on an idle chain, use a dedicated
`IrohaGrpc` client. Call its `close()` method from the controlling thread
and then join the worker. This cancels all active calls on that client,
so the worker can handle `grpc.StatusCode.CANCELLED` during shutdown.
There is no need to reopen the stream every few seconds. After an
unexpected disconnect, compare block heights and use signed `GetBlock`
queries for missing heights. A new subscription only receives live commits.

## Add a second signatory and set the quorum

`Iroha.command` accepts a [command name and its fields](../schema/commands.proto).
For an account with one signatory and a quorum of one, use the current
signatory to authorize adding a second public key and raising the quorum.
Confirm access to both signing keys before changing the quorum.

```python
from iroha import Iroha, IrohaCrypto

def configure_two_signers(account, first_key, second_public_key):
    client = Iroha(account)
    tx = client.transaction([
        client.command('AddSignatory', account_id=account, public_key=second_public_key),
        client.command('SetAccountQuorum', account_id=account, quorum=2),
    ])
    return IrohaCrypto.sign_transaction(tx, first_key)
```

Wait for this transaction to commit. Future transactions for this account
need `quorum=2` and two signatures over the same payload. Signers can
independently inspect and sign a transaction. On a node with multisignature
transactions enabled, [mst-example.py](mst-example.py) illustrates querying
`GetPendingTransactions` and adding a signature. Review each pending
transaction before signing it.

## Delegate and revoke access

The transaction creator grants a specific right over its own account to
the named delegate. The creator needs the corresponding grant permission.
Use the same delegate and permission to revoke access.

```python
from iroha import Iroha
from iroha.primitive_pb2 import can_set_my_account_detail

def delegate_details(account, delegate, *, revoke=False):
    client = Iroha(account)
    command = client.command('RevokePermission' if revoke else 'GrantPermission',
                             account_id=delegate, permission=can_set_my_account_detail)
    return client.transaction([command], quorum=2)
```

For the two-signatory account above, sign the returned transaction with
both keys before submitting it. `IrohaCrypto.sign_transaction(tx, key)`
appends a signature in place. For a single-signatory account use
`quorum=1`. See [tx-example.py](tx-example.py) for a grant followed by a
`SetAccountDetail` transaction from the delegate.

To assign broader rights, authorized administrators can use `CreateRole`
with a list of [role permissions](../schema/primitive.proto), then
`AppendRole` or `DetachRole` with `account_id` and `role_name`. Query
`GetAccount` for assigned roles and `GetRolePermissions` for their rights.
