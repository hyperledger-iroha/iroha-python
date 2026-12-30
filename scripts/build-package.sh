#!/usr/bin/env bash
# Build the Iroha 1 sdist and wheel, then run the unit tests on the installed wheel.
#
# Usage: scripts/build-package.sh VERSION OUTPUT_DIRECTORY
#
# setup.py is a template. VERSION replaces its placeholder in a disposable copy,
# so the checkout stays unchanged.
set -euo pipefail

if [ "$#" -ne 2 ]; then
  echo "Usage: $0 VERSION OUTPUT_DIRECTORY" >&2
  exit 2
fi
version=$1
mkdir -p "$2"
output=$(cd "$2" && pwd)
root=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d "${RUNNER_TEMP:-${TMPDIR:-/tmp}}/iroha1.XXXXXX")
trap 'rm -rf "$work"' EXIT

mkdir "$work/src"
cp -R "$root/LICENSE" "$root/README.md" "$root/iroha" "$work/src/"
python3 - "$root/setup.py" "$work/src/setup.py" "$version" <<'PY'
from pathlib import Path
import sys

source, target, version = sys.argv[1:]
template = Path(source).read_text(encoding="utf-8")
token = "{{ PYPI_VERSION }}"
if template.count(token) != 1:
    raise SystemExit("Expected one version placeholder in setup.py")
Path(target).write_text(template.replace(token, version), encoding="utf-8")
PY

python3 -m venv "$work/venv"
python="$work/venv/bin/python"
"$python" -m pip install --quiet build twine

# The wheel is built from the sdist, which proves that the sdist is complete.
"$python" -m build --outdir "$work/dist" "$work/src"
"$python" -m twine check --strict "$work"/dist/*
if [ ! -f "$work/dist/iroha-$version.tar.gz" ] || [ ! -f "$work/dist/iroha-$version-py3-none-any.whl" ]; then
  echo "Unexpected package files for version $version:" >&2
  ls "$work/dist" >&2
  exit 1
fi

# Run the tests from outside the checkout so that they import the installed wheel.
python3 -m venv "$work/test"
python="$work/test/bin/python"
"$python" -m pip install -r "$root/dev-requirements.txt" pytest "$work/dist/iroha-$version-py3-none-any.whl"
"$python" -m pip check
cp -R "$root/iroha/tests/unit" "$work/unit"
(cd "$work" && "$python" -I -m pytest -q unit)

cp "$work"/dist/* "$output/"
ls -l "$output"
