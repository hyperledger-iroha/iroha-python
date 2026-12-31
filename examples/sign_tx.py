# Copyright contributors to Hyperledger Iroha.
# SPDX-License-Identifier: Apache-2.0

"""Build, sign and decode an Iroha 2 transaction without sending it."""

from iroha2 import Client, Instruction, KeyPair, SignedTransaction


def sign_registration(client, domain):
    transaction = client.build_transaction(
        Instruction.register_domain(domain), metadata={"purpose": "example"}
    )
    return transaction.encode_hex()


if __name__ == "__main__":
    key_pair = KeyPair.random()
    client = Client.create(
        key_pair=key_pair,
        account_id=f"{key_pair.public_key}@wonderland",
        web_login="demo",
        password="demo",
        api_url="http://127.0.0.1:8080/",
        chain_id="00000000-0000-0000-0000-000000000000",
    )
    encoded = sign_registration(client, "garden")
    decoded = SignedTransaction.decode_hex(encoded)
    print("Signed by", decoded.authority())
    print("Signed transaction", decoded.encode_hex())
