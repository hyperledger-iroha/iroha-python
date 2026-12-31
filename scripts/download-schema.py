#!/usr/bin/env python3
#
# Copyright Soramitsu Co., Ltd. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0
#
"""Refresh the shared model schema from the Iroha 1.6.0 release."""

from pathlib import Path
from tempfile import TemporaryDirectory
import urllib.request

SCHEMA = Path(__file__).resolve().parents[1] / 'schema'
BASE_URL = ('https://raw.githubusercontent.com/hyperledger-iroha/iroha/'
            '1.6.0/shared_model/schema/')
FILES = [
    'block.proto',
    'commands.proto',
    'endpoint.proto',
    'primitive.proto',
    'proposal.proto',
    'qry_responses.proto',
    'queries.proto',
    'transaction.proto',
]


def main():
    # A failed download must leave the checked-in schema intact.
    with TemporaryDirectory(dir=SCHEMA) as tmp:
        for name in FILES:
            print('Downloading', name)
            with urllib.request.urlopen(BASE_URL + name, timeout=30) as response:
                (Path(tmp) / name).write_bytes(response.read())
        for name in FILES:
            (Path(tmp) / name).replace(SCHEMA / name)


if __name__ == '__main__':
    main()
