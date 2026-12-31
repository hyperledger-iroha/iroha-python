# Copyright contributors to Hyperledger Iroha.
# SPDX-License-Identifier: Apache-2.0

"""Register an account once on the disposable Iroha 2 network."""

from iroha2 import Instruction

EXAMPLE_PUBLIC_KEY = (
    "ed01206EA0DD4252E4EAE48F60159CE2DBDAA5F324B34C09840CC0897FCD27DD47FED4"
)


def register_account(client, public_key, domain="wonderland"):
    account = f"{public_key}@{domain}"
    if account in client.query_all_accounts_in_domain(domain):
        print("Account already exists", account)
        return None

    return client.submit_executable_only_success(Instruction.register_account(account))


if __name__ == "__main__":
    from tests import client

    register_account(client, EXAMPLE_PUBLIC_KEY)
    print("Accounts", client.query_all_accounts_in_domain("wonderland"))
