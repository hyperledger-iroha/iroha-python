// Copyright contributors to Hyperledger Iroha.
// SPDX-License-Identifier: Apache-2.0

use pyo3::{
    exceptions::{PyRuntimeError, PyValueError},
    prelude::*,
    types::PyDict,
};

use iroha::client::Client as IrohaClient;
use iroha::config::Config as IrohaClientConfig;
use iroha::config::{BasicAuth, WebLogin};

use std::num::NonZeroU64;
use std::str::FromStr;

use crate::data_model::account::PyAccount;
use crate::data_model::asset::{PyAsset, PyAssetDefinition};
use crate::data_model::block::*;
use crate::data_model::crypto::*;
use crate::data_model::domain::PyDomain;
use crate::data_model::metadata;
use crate::data_model::role::*;
use crate::data_model::tx::*;
use crate::isi::extract_instructions;
use iroha_crypto::{Hash, HashOf};
use iroha_data_model::account::AccountId;
use iroha_data_model::prelude::*;
use iroha_data_model::ChainId;

use iroha_data_model::query;

#[allow(unsafe_code)]
const DEFAULT_TRANSACTION_TIME_TO_LIVE_MS: NonZeroU64 =
    unsafe { NonZeroU64::new_unchecked(100_000) };
const DEFAULT_TRANSACTION_STATUS_TIMEOUT_MS: u64 = 15_000;
const DEFAULT_ADD_TRANSACTION_NONCE: bool = false;

#[pyclass]
pub struct Client {
    client: IrohaClient,
}

#[pymethods]
impl Client {
    #[staticmethod]
    fn create(
        key_pair: &PyKeyPair,
        account_id: &str,
        web_login: &str,
        password: &str,
        api_url: &str,
        chain_id: &str,
    ) -> PyResult<Self> {
        let mut torii_api_url = url::Url::parse(api_url)
            .map_err(|err| PyValueError::new_err(format!("Invalid api_url: {err}")))?;
        if !matches!(torii_api_url.scheme(), "http" | "https") {
            return Err(PyValueError::new_err("api_url must use HTTP or HTTPS"));
        }
        // We construct Config directly, so match the Rust config parser here.
        // The client requires a directory path when joining endpoint names.
        if !torii_api_url.path().ends_with('/') {
            torii_api_url.set_path(&format!("{}/", torii_api_url.path()));
        }

        let config = IrohaClientConfig {
            chain: ChainId::from(chain_id),
            account: AccountId::from_str(account_id)
                .map_err(|e| PyValueError::new_err(e.to_string()))?,
            key_pair: key_pair.clone().into(),
            basic_auth: Some(BasicAuth {
                web_login: WebLogin::from_str(web_login)
                    .map_err(|e| PyValueError::new_err(e.to_string()))?,
                password: iroha::secrecy::SecretString::new(password.to_string()),
            }),
            torii_api_url,
            transaction_ttl: std::time::Duration::from_millis(
                DEFAULT_TRANSACTION_TIME_TO_LIVE_MS.into(),
            ),
            transaction_status_timeout: std::time::Duration::from_millis(
                DEFAULT_TRANSACTION_STATUS_TIMEOUT_MS,
            ),
            // deprecated, does nothing.
            transaction_add_nonce: DEFAULT_ADD_TRANSACTION_NONCE,
        };
        Ok(Self {
            client: IrohaClient::new(config),
        })
    }

    /// Return the peer's status counters and uptime in seconds and nanoseconds.
    fn get_status(&self, py: Python<'_>) -> PyResult<Py<PyDict>> {
        let status = py
            .allow_threads(|| self.client.get_status())
            .map_err(|err| PyRuntimeError::new_err(format!("Status request failed: {err:#}")))?;
        let result = PyDict::new(py);
        result.set_item("peers", status.peers)?;
        result.set_item("blocks", status.blocks)?;
        result.set_item("txs_approved", status.txs_approved)?;
        result.set_item("txs_rejected", status.txs_rejected)?;
        let uptime = PyDict::new(py);
        uptime.set_item("secs", status.uptime.0.as_secs())?;
        uptime.set_item("nanos", status.uptime.0.subsec_nanos())?;
        result.set_item("uptime", uptime)?;
        result.set_item("view_changes", status.view_changes)?;
        result.set_item("queue_size", status.queue_size)?;
        Ok(result.into())
    }

    /// Build and sign a transaction locally, without submitting it to Torii.
    fn build_transaction(
        &self,
        py: Python<'_>,
        instructions: PyObject,
        metadata: Option<&PyDict>,
    ) -> PyResult<PySignedTransaction> {
        let instructions = extract_instructions(py, instructions)?;
        let metadata = metadata::from_dict(metadata)?;
        Ok(self.client.build_transaction(instructions, metadata).into())
    }

    /// Submit instructions and return the transaction hash without waiting for a block.
    fn submit_executable(
        &self,
        py: Python<'_>,
        isi: PyObject,
        metadata: Option<&PyDict>,
    ) -> PyResult<String> {
        let instructions = extract_instructions(py, isi)?;
        let metadata = metadata::from_dict(metadata)?;
        py.allow_threads(|| self.client.submit_all_with_metadata(instructions, metadata))
            .map(|hash| hash.to_string())
            .map_err(|err| {
                PyRuntimeError::new_err(format!("Transaction submission failed: {err:#}"))
            })
    }

    /// Wait for a committed transaction or return the rejection or timeout reason.
    fn submit_executable_only_success(
        &self,
        py: Python<'_>,
        isi: PyObject,
        metadata: Option<&PyDict>,
    ) -> PyResult<String> {
        let instructions = extract_instructions(py, isi)?;
        let metadata = metadata::from_dict(metadata)?;
        // The Rust client starts listening before submission and ignores queued events.
        py.allow_threads(|| {
            self.client
                .submit_all_blocking_with_metadata(instructions, metadata)
        })
        .map(|hash| hash.to_string())
        .map_err(|err| PyRuntimeError::new_err(format!("Transaction confirmation failed: {err:#}")))
    }

    fn query_all_domains(&self) -> PyResult<Vec<String>> {
        let val = self
            .client
            .query(query::domain::FindDomains)
            .execute_all()
            .map_err(|e| PyRuntimeError::new_err(format!("{e:?}")))?;

        let mut items = Vec::new();
        for item in val {
            items.push(item.id.to_string());
        }
        Ok(items)
    }

    fn query_all_accounts(&self) -> PyResult<Vec<String>> {
        let val = self
            .client
            .query(query::account::FindAccounts)
            .execute_all()
            .map_err(|e| PyRuntimeError::new_err(format!("{e:?}")))?;

        let mut items = Vec::new();
        for item in val {
            items.push(item.id.to_string());
        }
        Ok(items)
    }

    fn query_all_accounts_in_domain(&self, domain_id: &str) -> PyResult<Vec<String>> {
        let domain = DomainId::from_str(domain_id)
            .map_err(|err| PyValueError::new_err(format!("Invalid domain ID: {err}")))?;
        self.client
            .query(query::account::FindAccounts)
            .filter_with(|account| account.id.domain.eq(domain))
            .select_with(|account| account.id)
            .execute_all()
            .map(|ids| ids.iter().map(ToString::to_string).collect())
            .map_err(|err| PyRuntimeError::new_err(format!("Account query failed: {err:?}")))
    }

    /// Request only asset IDs. No asset balances or Store values are needed here.
    fn query_all_assets(&self, py: Python<'_>) -> PyResult<Vec<String>> {
        py.allow_threads(|| {
            self.client
                .query(query::asset::FindAssets)
                .select_with(|asset| asset.id)
                .execute_all()
        })
        .map(|ids| ids.iter().map(ToString::to_string).collect())
        .map_err(|err| PyRuntimeError::new_err(format!("Asset ID query failed: {err:?}")))
    }

    fn query_all_assets_owned_by_account(
        &self,
        py: Python<'_>,
        account_id: &str,
    ) -> PyResult<Vec<String>> {
        let account = AccountId::from_str(account_id)
            .map_err(|err| PyValueError::new_err(format!("Invalid account ID: {err}")))?;
        py.allow_threads(|| {
            self.client
                .query(query::asset::FindAssets)
                .filter_with(|asset| asset.id.account.eq(account))
                .select_with(|asset| asset.id)
                .execute_all()
        })
        .map(|ids| ids.iter().map(ToString::to_string).collect())
        .map_err(|err| PyRuntimeError::new_err(format!("Account asset ID query failed: {err:?}")))
    }

    fn query_all_asset_definitions(&self) -> PyResult<Vec<String>> {
        let val = self
            .client
            .query(query::asset::FindAssetsDefinitions)
            .execute_all()
            .map_err(|e| PyRuntimeError::new_err(format!("{e:?}")))?;

        let mut items = Vec::new();
        for item in val {
            items.push(item.id.to_string());
        }
        Ok(items)
    }

    /// Return the full domain record, including its metadata or value.
    fn query_domain(&self, domain_id: &str) -> PyResult<PyDomain> {
        let id = DomainId::from_str(domain_id)
            .map_err(|err| PyValueError::new_err(format!("Invalid domain ID: {err}")))?;
        self.client
            .query(query::domain::FindDomains)
            .filter_with(|item| item.id.eq(id))
            .execute_single()
            .map(Into::into)
            .map_err(|err| PyRuntimeError::new_err(format!("Domain query failed: {err:?}")))
    }

    /// Return the full account record, including its metadata or value.
    fn query_account(&self, account_id: &str) -> PyResult<PyAccount> {
        let id = AccountId::from_str(account_id)
            .map_err(|err| PyValueError::new_err(format!("Invalid account ID: {err}")))?;
        self.client
            .query(query::account::FindAccounts)
            .filter_with(|item| item.id.eq(id))
            .execute_single()
            .map(Into::into)
            .map_err(|err| PyRuntimeError::new_err(format!("Account query failed: {err:?}")))
    }

    /// Return the full asset definition record, including its metadata or value.
    fn query_asset_definition(&self, asset_definition_id: &str) -> PyResult<PyAssetDefinition> {
        let id = AssetDefinitionId::from_str(asset_definition_id)
            .map_err(|err| PyValueError::new_err(format!("Invalid asset definition ID: {err}")))?;
        self.client
            .query(query::asset::FindAssetsDefinitions)
            .filter_with(|item| item.id.eq(id))
            .execute_single()
            .map(Into::into)
            .map_err(|err| {
                PyRuntimeError::new_err(format!("AssetDefinition query failed: {err:?}"))
            })
    }

    /// Return the full asset record, including its metadata or value.
    fn query_asset(&self, asset_id: &str) -> PyResult<PyAsset> {
        let id = AssetId::from_str(asset_id)
            .map_err(|err| PyValueError::new_err(format!("Invalid asset ID: {err}")))?;
        self.client
            .query(query::asset::FindAssets)
            .filter_with(|item| item.id.eq(id))
            .execute_single()
            .map(Into::into)
            .map_err(|err| PyRuntimeError::new_err(format!("Asset query failed: {err:?}")))
    }

    fn query_all_block_headers(&self) -> PyResult<Vec<PyBlockHeader>> {
        let val = self
            .client
            .query(query::block::FindBlockHeaders)
            .execute_all()
            .map_err(|e| PyRuntimeError::new_err(format!("{e:?}")))?;

        let mut items = Vec::new();
        for item in val {
            items.push(item.into());
        }
        Ok(items)
    }

    fn query_all_roles(&self, py: Python<'_>) -> PyResult<Vec<PyRole>> {
        py.allow_threads(|| self.client.query(query::role::FindRoles).execute_all())
            .map(|roles| roles.into_iter().map(PyRole).collect())
            .map_err(|e| PyRuntimeError::new_err(format!("{e:?}")))
    }

    fn query_all_role_ids(&self) -> PyResult<Vec<String>> {
        let val = self
            .client
            .query(query::role::FindRoleIds)
            .execute_all()
            .map_err(|e| PyRuntimeError::new_err(format!("{e:?}")))?;

        let mut items = Vec::new();
        for item in val {
            items.push(item.to_string());
        }
        Ok(items)
    }

    /// Direct grants only. Inspect the account's roles for inherited permissions.
    fn query_all_permissions_of_account(
        &self,
        py: Python<'_>,
        account_id: &str,
    ) -> PyResult<Vec<PyPermission>> {
        let id =
            AccountId::from_str(account_id).map_err(|e| PyValueError::new_err(e.to_string()))?;
        py.allow_threads(|| {
            self.client
                .query(query::permission::FindPermissionsByAccountId { id })
                .execute_all()
        })
        .map(|items| items.into_iter().map(PyPermission).collect())
        .map_err(|e| PyRuntimeError::new_err(format!("Account permission query failed: {e:?}")))
    }

    fn query_all_roles_of_account(&self, account_id: &str) -> PyResult<Vec<String>> {
        let val = self
            .client
            .query(query::role::FindRolesByAccountId {
                id: AccountId::from_str(account_id)
                    .map_err(|e| PyValueError::new_err(e.to_string()))?,
            })
            .execute_all()
            .map_err(|e| PyRuntimeError::new_err(format!("{e:?}")))?;

        let mut items = Vec::new();
        for item in val {
            items.push(item.to_string());
        }
        Ok(items)
    }

    fn query_all_transactions(&self) -> PyResult<Vec<PyCommittedTransaction>> {
        let val = self
            .client
            .query(query::transaction::FindTransactions)
            .execute_all()
            .map_err(|e| PyRuntimeError::new_err(format!("{e:?}")))?;

        let mut items = Vec::new();
        for item in val {
            items.push(item.into());
        }
        Ok(items)
    }

    fn query_all_transactions_by_account(
        &self,
        account_id: &str,
    ) -> PyResult<Vec<PyCommittedTransaction>> {
        let val = self
            .client
            .query(query::transaction::FindTransactions)
            .execute_all()
            .map_err(|e| PyRuntimeError::new_err(format!("{e:?}")))?;

        let mut items = Vec::new();
        for item in val {
            if item.value.payload().authority.to_string() == account_id {
                items.push(item.into());
            }
        }
        Ok(items)
    }

    fn query_transaction_by_hash(
        &self,
        tx_hash: [u8; Hash::LENGTH],
    ) -> PyResult<PyCommittedTransaction> {
        let val = self
            .client
            .query(query::transaction::FindTransactions)
            .execute_all()
            .map_err(|e| PyRuntimeError::new_err(format!("{e:?}")))?;

        for item in val {
            if item.value.hash() == HashOf::from_untyped_unchecked(Hash::prehashed(tx_hash)) {
                return Ok(item.into());
            }
        }
        Err(PyRuntimeError::new_err("Transaction not found."))
    }
}

pub fn register_items(_py: Python<'_>, module: &PyModule) -> PyResult<()> {
    module.add_class::<Client>()?;
    Ok(())
}
