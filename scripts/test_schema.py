# Copyright Soramitsu Co., Ltd. All Rights Reserved.
# SPDX-License-Identifier: Apache-2.0
"""Exercise the schema tools offline in a disposable checkout."""

from io import BytesIO
from pathlib import Path
import runpy
import shutil
import subprocess
import urllib.request

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def checkout(tmp_path):
    scripts = tmp_path / 'scripts'
    scripts.mkdir()
    for name in ('download-schema.py', 'compile-proto.py'):
        shutil.copy(ROOT / 'scripts' / name, scripts)
    shutil.copytree(ROOT / 'schema', tmp_path / 'schema')
    (tmp_path / 'iroha').mkdir()
    return tmp_path


def contents(directory):
    return {p.name: p.read_bytes() for p in directory.iterdir()}


def test_refresh_reproduces_checked_in_modules(checkout, monkeypatch):
    schema = checkout / 'schema'
    for proto in schema.glob('*.proto'):
        proto.unlink()

    def download(url, *, timeout):
        assert url.startswith('https://raw.githubusercontent.com/hyperledger-iroha/'
                              'iroha/1.6.0/shared_model/schema/')
        return BytesIO((ROOT / 'schema' / Path(url).name).read_bytes())

    monkeypatch.setattr(urllib.request, 'urlopen', download)
    runpy.run_path(str(checkout / 'scripts/download-schema.py'), run_name='__main__')
    assert contents(schema) == contents(ROOT / 'schema')
    runpy.run_path(str(checkout / 'scripts/compile-proto.py'), run_name='__main__')
    assert contents(checkout / 'iroha') == {
        p.name: p.read_bytes() for p in (ROOT / 'iroha').glob('*_pb2*.py')
    }


def test_download_failure_preserves_schema(checkout, monkeypatch):
    def download(url, *, timeout):
        if url.endswith('endpoint.proto'):
            raise TimeoutError
        return BytesIO(b'changed')

    monkeypatch.setattr(urllib.request, 'urlopen', download)
    with pytest.raises(TimeoutError):
        runpy.run_path(str(checkout / 'scripts/download-schema.py'), run_name='__main__')
    assert contents(checkout / 'schema') == contents(ROOT / 'schema')


def test_grpc_failure_preserves_modules(checkout):
    # The message compiler succeeds, then the service compiler fails.
    (checkout / 'schema/endpoint.proto').unlink()
    (checkout / 'iroha/block_pb2.py').write_bytes(b'original')
    with pytest.raises(subprocess.CalledProcessError):
        runpy.run_path(str(checkout / 'scripts/compile-proto.py'), run_name='__main__')
    assert contents(checkout / 'iroha') == {'block_pb2.py': b'original'}
