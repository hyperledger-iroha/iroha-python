# Python SDK recipes for Iroha 2

These recipes use the Iroha **2.0.0-rc.1.5** client in
[Cargo.lock](../Cargo.lock), commit `339a7fc5`. The wheel uses the Python
version spelling `2.0.0rc1.post5`. The final number identifies the incremental
release of RC1. Match the peer to this revision for full record queries and
transactions. RC2 changed the asset model. The two list methods request only
asset IDs, which have the same encoding in RC1.5 and RC2.0.

## Build and check the installed wheel

Follow the [build and install instructions](../README.md#build-and-install-the-sdk)
to create a virtual environment, build the locked wheel and run the unit tests.

The unit tests use a local HTTP fixture. To run the following recipes, start a
disposable matching Iroha network with its default genesis and Torii at
`http://127.0.0.1:8080/`. The example account and its test credentials are
public in [tests](../tests/__init__.py). Use them only on a disposable network.

## Check status and list assets

```python
from tests import account_id, client

status = client.get_status()
print("Height", status["blocks"], "queued transactions", status["queue_size"])
print("All domains", client.query_all_domains())
print("Accounts", client.query_all_accounts_in_domain("wonderland"))
for asset_id in client.query_all_assets_owned_by_account(account_id):
    print(asset_id, client.query_asset(asset_id).value)
```

To use your own account, see `load_client` in [the transfer example](6.transfer.py).
Give it a text file containing a JSON object with `account_id`, `api_url` and
`chain_id`. Pass the matching `KeyPair`, web login and password separately at
runtime. Use an HTTP or HTTPS URL. If Torii runs behind a reverse proxy,
`https://example.org/torii` and `https://example.org/torii/` both send
status requests to `https://example.org/torii/status`. The signer needs
permission to register the objects used in the examples.

## Define an asset with Python arguments

Both `NewAssetDefinition` and `Instruction.register_asset_definition` accept
a string ID or an `AssetDefinitionId`. The default is an integer quantity
(`"q"`, equivalent to `"Numeric(0)"`) that can be minted repeatedly.

```python
from iroha2 import Instruction, Mintable, NewAssetDefinition

units = NewAssetDefinition("units#wonderland", value_type="q", mintable=True)
register = Instruction.register_asset_definition(
    "points#wonderland", value_type="Numeric(2)", mintable=Mintable.ONCE
)
```

Use `"Numeric"` for an unconstrained scale, `"Numeric(2)"` for up to two
decimal places or `"Store"` for a metadata map. The existing `AssetType`
constructors also work. Set `mintable=False` to prohibit minting entirely,
or pass `Mintable.ONCE` to allow one mint. In the instruction helper,
`mintable` is a keyword-only argument. The third positional argument remains
the metadata dictionary. Creating the instruction sends no transaction.

## Register a domain, an account and an asset

Run these independent examples from the checkout root on the disposable
RC1.5 network. They reuse the test client. The account and asset examples
use the existing `wonderland` domain.

```sh
PYTHONPATH=. python docs-recipes/3.register-domain.py
PYTHONPATH=. python docs-recipes/4.register-account.py
PYTHONPATH=. python docs-recipes/5.register-and-mint.py
```

Each script checks for its target first and skips registration if present.
The last script registers `time#wonderland` and mints five units in one
transaction. Rerunning it leaves the existing balance unchanged. Each
submission waits for confirmation and reports rejection or timeout.
After a timeout, check the transaction status before retrying.

## Mint and transfer units

```sh
PYTHONPATH=. python docs-recipes/6.transfer.py
```

[The script](6.transfer.py) creates a fresh domain and recipient account,
registers a numeric definition, and mints five units for the sender. It then
submits `Instruction.transfer(2, source_asset_id, recipient_account_id)`.
The sender keeps three units and the recipient receives two. The recipient's
test key is discarded at exit.

Use `submit_executable_only_success` to wait for the committed block before
querying the result. `submit_executable` returns the transaction hash after
submission. A timeout can occur even when the network later commits the
transaction. Check its status before retrying.

### Exact fractional amounts

For an asset definition that permits four fractional digits, build the
amount from decimal text. A Python float may have lost precision before
it reaches the SDK.

```python
from decimal import Decimal
from iroha2 import Instruction

amount = Decimal("1.2300")
mint = Instruction.mint_asset(amount, source_asset_id)
transfer = Instruction.transfer(amount, source_asset_id, recipient_account_id)
```

`Asset.value`, `mint_asset` and `transfer` preserve the decimal coefficient
and scale, including trailing fractional zeros. A positive exponent expands
to an integer. RC1.5 accepts a non-negative 96-bit coefficient and at most
28 fractional digits. The SDK rejects out-of-range decimals, infinities,
NaNs and booleans before signing. The peer also checks the scale allowed by
the asset definition.

## Store a certificate and read metadata

```sh
PYTHONPATH=. python docs-recipes/5.1.asset-metadata.py
python -m pytest tests/test_recipes.py
```

[The certificate example](5.1.asset-metadata.py) puts the issuer and field
names on the asset definition. An individual Store asset holds a title, year
and loan status. A separate dictionary on the signed transaction records the
purpose. Use string keys and JSON values. Integer values must be between
`-(2**63)` and `2**64 - 1`, inclusive, even inside nested objects or lists.
The SDK rejects larger magnitudes to avoid converting integers to floats.
Every read returns a copy, so editing
a returned dictionary does not change the ledger. Metadata is visible to
readers of the relevant record. Keep credentials out of it.

The [integration tests](../tests/test_recipes.py) check ownership, balances,
registration metadata, the stored record and the transaction receipt.

## Inspect and revoke permissions

Run the [access control example](7.access-control.py) on the disposable
network.

```sh
PYTHONPATH=. python docs-recipes/7.access-control.py
```

The signer creates a new domain and a recipient there. It delegates
`CanRegisterAccount` in that domain, reads the recipient's direct grants,
and revokes the grant. The second query should return an empty list.
A grant or revocation must be authorized by the network's executor.
The default RC1.5 executor allows the domain owner to make these changes.

Permission instructions take a pair of the permission name and JSON text,
such as `("CanRegisterAccount", json.dumps({"domain": domain}))`.
Use `"null"` for a JSON null payload. The SDK checks the JSON and leaves
permission names, payload schemas and authorization to the executor.
A queried `Permission` exposes the pair as `(p.name, p.payload)`. Use
`json.loads(p.payload)` to read the value.

`query_all_permissions_of_account` returns direct grants only. To inspect
role-based access on a configured client, run the following for an existing
`account_id`.

```python
role_ids = set(client.query_all_roles_of_account(account_id))
for role in client.query_all_roles():
    if role.role_id in role_ids:
        print(role.role_id, [(p.name, p.payload) for p in role.permissions])
```

Use `Instruction.register_role(role_id, owner_id, [permission])` to create
a role. The default executor requires
`CanManageRoles` for this. Use `grant_role` or `revoke_role` with
`(role_id, account_id)` to change membership. Use `grant_role_permission`
or `revoke_role_permission` with `(permission, role_id)` to change what the
role grants to all members. Submit each instruction through
`client.submit_executable_only_success` and query again to check the result.
Revoking a direct grant leaves role assignments and ownership unchanged.

## Multisignature accounts

Use an existing RC1.5 multisignature account and a separate client for each
signatory. The [matching CLI guide](https://github.com/hyperledger-iroha/iroha/blob/v2.0.0-rc.1.5/crates/iroha_cli/docs/multisig.md)
covers registration and listing pending proposals. **On this release, anyone
with the multisignature account's private key can operate it directly.**
Role membership alone does not set a signature quorum.

For example, suppose the multisignature account owns a domain and the
signatories want to register a new account there. Set `multisig_id` and
`recipient_id` to the full account IDs. The proposer builds the instruction
list and submits it through their own configured client.

```python
from iroha2 import Instruction

actions = [Instruction.register_account(recipient_id)]
proposal_id = Instruction.multisig_instructions_hash(actions)
proposal = Instruction.multisig_propose(multisig_id, actions)
transaction_hash = proposer_client.submit_executable_only_success(proposal)
```

The proposer supplies the first approval. The proposal uses the account's
default lifetime. For a shorter lifetime, pass a positive integer such as
`transaction_ttl_ms=60000` to `multisig_propose`. The executor checks the
account's limit. The returned transaction hash identifies this submission.
The proposal ID depends only on the ordered instructions.

From another registered signatory's account, use `iroha multisig list all`
to inspect the pending proposal. Check the account, permissions, contents,
expiry and existing approvals. If another approval is needed, reconstruct
the intended actions independently and compare their hash to the listed
proposal ID before signing.

```python
from iroha2 import Instruction

reviewed = [Instruction.register_account(recipient_id)]
if Instruction.multisig_instructions_hash(reviewed).lower() != listed_id.lower():
    raise ValueError("The pending proposal differs from the reviewed instructions")
approval = Instruction.multisig_approve(multisig_id, reviewed)
approver_client.submit_executable_only_success(approval)
```

`multisig_approve` computes the hash from the reviewed instructions. It accepts
a single instruction or a nonempty sequence. A committed approval can still
leave the proposal below quorum. Check the resulting ledger state before
repeating the operation.

## Build a signed transaction offline

Use `client.build_transaction(instructions, metadata=None)` with one
instruction or a nonempty sequence. It signs locally and returns a
`SignedTransaction`. To inspect the encoded result, run the
[transaction example](../examples/sign_tx.py). The
[message example](../examples/sign_email.py) signs a digest and obtains
the raw bytes with `bytes(signature)`. Both use disposable keys.

```sh
python examples/sign_tx.py
python examples/sign_email.py
```

A regular RC1.5 account ID includes one public key. The protocol has no
instruction to mint or burn signatories on that ID. For approvals by
multiple signers, use the [multisignature instructions](#multisignature-accounts).

## Work with identifiers

Queries and instructions accept a domain, account, asset definition or
asset ID as text or as the corresponding Python object. Use `from_string`
to parse the IDs returned by list queries. Typed IDs compare by value.
For example, to build a mint instruction for an existing account, use
the following with its full `account_id`.

```python
from iroha2 import AccountId, AssetId, Instruction

owner = AccountId.from_string(account_id)
holding = AssetId("apple#wonderland", owner)
assert holding.account_id == owner
mint = Instruction.mint_asset(value=5, asset_id=holding)
```

Pass `holding` to `client.query_asset(holding)` to read the record after
the transaction commits. IDs are mutable. For dictionary keys use
`str(holding)` to capture the current identifier.
