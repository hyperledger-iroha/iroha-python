# Copyright contributors to Hyperledger Iroha.
# SPDX-License-Identifier: Apache-2.0

"""Sign a sample message digest locally with a disposable key."""

from iroha2 import KeyPair, hash


def sign_email(email, key_pair):
    digest = bytes(hash(email.encode("utf-8")))
    return bytes(key_pair.sign(digest))


if __name__ == "__main__":
    print(sign_email("email@example.org", KeyPair.random()).hex())
