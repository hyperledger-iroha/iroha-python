# Copyright contributors to Hyperledger Iroha.
# SPDX-License-Identifier: Apache-2.0

"""Grant and remove one domain-scoped permission on a disposable network."""

import json
from uuid import uuid4

from iroha2 import Instruction, KeyPair


def temporary_grant(client, recipient_key):
    domain = f"store{uuid4().hex}"
    recipient = f"{recipient_key}@{domain}"
    client.submit_executable_only_success(
        [
            Instruction.register_domain(domain),
            Instruction.register_account(recipient),
        ]
    )

    # The signer owns the new domain. Only delegate registration there.
    permission = ("CanRegisterAccount", json.dumps({"domain": domain}))
    client.submit_executable_only_success(
        Instruction.grant_permission(permission, recipient)
    )
    try:
        granted = client.query_all_permissions_of_account(recipient)
    finally:
        client.submit_executable_only_success(
            Instruction.revoke_permission(permission, recipient)
        )
    return recipient, granted, client.query_all_permissions_of_account(recipient)


if __name__ == "__main__":
    from tests import client

    recipient, granted, remaining = temporary_grant(client, KeyPair.random().public_key)
    print("Recipient", recipient)
    print("Direct grants before revocation", [(p.name, p.payload) for p in granted])
    print("Direct grants after revocation", [(p.name, p.payload) for p in remaining])
