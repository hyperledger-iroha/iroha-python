# Iroha Python

Python library for **Hyperledger Iroha 2**.

This README provides essential information on how to install, build, and test the library, as well as useful references for deeper exploration.

## Table of Contents
1. [Description](#description)
2. [Library Version](#library-version)
3. [Environment Requirements](#environment-requirements)
4. [Installation and Build](#installation-and-build)
5. [Verification of Installation](#verification-of-installation)
6. [Running Tests](#running-tests)
7. [Additional Resources](#additional-resources)

## Description

This library offers a Python interface for **Hyperledger Iroha 2**, providing classes and methods needed to integrate Iroha functionality into your Python projects. It covers core entities such as `Account`, `Asset`, `Domain`, `Transaction`, and many others.

## Library Version

- If you are using the **latest Iroha release** (iroha2 MVP), please use the `main` branch.
- If you are using **rc20**, switch to the `stable` branch.

## Environment Requirements

- Install Rust with rustup and Python 3.12 with venv support.
- The integration tests also require a local Hyperledger Iroha 2 network.

## Installation and Build

Run these commands from the repository root in a POSIX shell. The Rust toolchain matches the one used in CI.

```sh
rustup toolchain install nightly-2024-09-09
rustup override set nightly-2024-09-09
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install "maturin>=1.3,<2.0"
wheel_dir="$(mktemp -d)"
maturin build --interpreter python --out "$wheel_dir"
python -m pip install "$wheel_dir"/iroha2-*.whl
```

A fresh output directory keeps older wheels for other Python versions or platforms out of the installation.

## Verification of Installation

Check that the active interpreter can import the extension and print its location.

```sh
python -c "import iroha2; print(iroha2.__file__)"
```

If Python reports `ModuleNotFoundError: No module named 'iroha2'`, activate the same virtual environment you used for installation.

## Running Tests

1. In the main Iroha 2 repository, start a local test network.

   ```sh
   scripts/test_env.py setup
   ```

2. Return to this repository and run the tests in the virtual environment.

   ```sh
   . .venv/bin/activate
   python -m pip install pytest faker allure-pytest
   python -m pytest tests/
   ```

## Additional Resources

- [Hyperledger Iroha 2 Documentation](https://github.com/hyperledger/iroha)
