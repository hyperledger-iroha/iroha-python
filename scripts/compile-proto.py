#!/usr/bin/env python3
#
# Copyright Soramitsu Co., Ltd. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0
#
"""Regenerate the checked-in Python modules with the pinned grpcio-tools."""

from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / 'schema'
PACKAGE = ROOT / 'iroha'


def main():
    protoc = [sys.executable, '-m', 'grpc_tools.protoc', f'--proto_path={SCHEMA}']
    # Stage both compiler runs and import fixes before touching the package.
    with TemporaryDirectory(dir=PACKAGE) as tmp:
        subprocess.run([*protoc, f'--python_out={tmp}', *sorted(SCHEMA.glob('*.proto'))],
                       check=True)
        subprocess.run([*protoc, f'--grpc_python_out={tmp}', SCHEMA / 'endpoint.proto'],
                       check=True)

        modules = list(Path(tmp).glob('*.py'))
        for module in modules:
            source = module.read_text(encoding='utf-8')
            source = re.sub(r'^import (\w+_pb2)\b', r'from . import \1', source,
                            flags=re.MULTILINE)
            module.write_text(source, encoding='utf-8', newline='\n')
        for module in modules:
            module.replace(PACKAGE / module.name)


if __name__ == '__main__':
    main()
