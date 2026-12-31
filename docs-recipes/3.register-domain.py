# Copyright contributors to Hyperledger Iroha.
# SPDX-License-Identifier: Apache-2.0

"""Register a domain once on the disposable Iroha 2 network."""

from iroha2 import Instruction


def register_domain(client, domain="looking_glass"):
    if domain in client.query_all_domains():
        print("Domain already exists", domain)
        return None

    return client.submit_executable_only_success(Instruction.register_domain(domain))


if __name__ == "__main__":
    from tests import client

    register_domain(client)
    print("Domains", client.query_all_domains())
