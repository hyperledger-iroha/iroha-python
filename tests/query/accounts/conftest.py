# Copyright contributors to Hyperledger Iroha.
# SPDX-License-Identifier: Apache-2.0

import allure  # type: ignore
import pytest

@pytest.fixture(scope="function", autouse=True)
def asset_test_setup():
    allure.dynamic.feature("Accounts")
    allure.dynamic.story("Account queries all accounts")
    allure.dynamic.label("permission", "no_permission_required")
