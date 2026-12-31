// Copyright contributors to Hyperledger Iroha.
// SPDX-License-Identifier: Apache-2.0

use crate::data_model::metadata;
use iroha::executor_data_model::isi::multisig::{MultisigApprove, MultisigPropose};
use iroha_crypto::HashOf;
use iroha_data_model::domain::NewDomain;
use iroha_data_model::isi::{Mint, Register, Transfer, Unregister};
use iroha_data_model::parameter::{
    BlockParameter, SmartContractParameter, SumeragiParameter, TransactionParameter,
};
use iroha_data_model::prelude::*;
use pyo3::{
    exceptions::{PyTypeError, PyValueError},
    prelude::*,
    types::{PyBool, PyDict, PyLong},
};
use std::{num::NonZeroU64, str::FromStr};

use crate::data_model::account::PyAccountId;
use crate::data_model::asset::{numeric_value, PyAssetId, PyNewAssetDefinition};
use crate::data_model::domain::PyDomainId;

// Use the same (name, JSON text) token format as register_role. The RC1 Json
// conversion can turn malformed JSON into a string, so verify the encoded value.
fn permission_token(py: Python<'_>, (name, payload): (&str, &str)) -> PyResult<Permission> {
    if name.trim().is_empty() {
        return Err(PyValueError::new_err("Permission name must not be empty"));
    }
    let loads = py.import("json")?.getattr("loads")?;
    let value = loads.call1((payload,))?;
    let permission = Permission::new(name.to_owned(), payload);
    if !loads.call1((permission.payload().get(),))?.eq(value)? {
        return Err(PyValueError::new_err(
            "Permission payload cannot be represented losslessly as JSON",
        ));
    }
    Ok(permission)
}

#[derive(Debug, Clone)]
#[pyclass(name = "Instruction")]
pub struct PyInstruction(pub InstructionBox);

pub(crate) fn extract_instructions(py: Python<'_>, isi: PyObject) -> PyResult<Vec<InstructionBox>> {
    if let Ok(single) = isi.extract::<PyInstruction>(py) {
        return Ok(vec![single.0]);
    }
    let list = isi.extract::<Vec<PyInstruction>>(py).map_err(|_| {
        PyValueError::new_err("Expected an Instruction or a sequence of Instructions")
    })?;
    if list.is_empty() {
        return Err(PyValueError::new_err(
            "At least one instruction is required",
        ));
    }
    Ok(list.into_iter().map(|instruction| instruction.0).collect())
}

#[pymethods]
impl PyInstruction {
    /// Propose an ordered set of instructions as a signatory of an existing
    /// RC1.5 multisig account. The proposer supplies the first approval.
    /// Omit transaction_ttl_ms to use the account's default lifetime.
    #[staticmethod]
    #[pyo3(signature = (account_id, instructions, *, transaction_ttl_ms=None))]
    fn multisig_propose(
        py: Python<'_>,
        account_id: &PyAny,
        instructions: PyObject,
        transaction_ttl_ms: Option<&PyAny>,
    ) -> PyResult<Self> {
        let account = PyAccountId::extract_id(account_id)?;
        let instructions = extract_instructions(py, instructions)?;
        let ttl =
            match transaction_ttl_ms {
                None => None,
                Some(value) => {
                    if value.is_instance_of::<PyBool>() || !value.is_instance_of::<PyLong>() {
                        return Err(PyTypeError::new_err(
                            "transaction_ttl_ms must be an integer",
                        ));
                    }
                    Some(NonZeroU64::new(value.extract::<u64>()?).ok_or_else(|| {
                        PyValueError::new_err("transaction_ttl_ms must be positive")
                    })?)
                }
            };
        Ok(Self(
            MultisigPropose::new(account, instructions, ttl).into(),
        ))
    }

    /// Return the proposal identifier used by the RC1.5 CLI. This hashes only
    /// the ordered instructions. Verify the account and expiry separately.
    #[staticmethod]
    fn multisig_instructions_hash(py: Python<'_>, instructions: PyObject) -> PyResult<String> {
        Ok(HashOf::new(&extract_instructions(py, instructions)?).to_string())
    }

    /// Approve the exact instructions you reviewed for this multisig account.
    /// The executor checks membership, expiry and quorum.
    #[staticmethod]
    fn multisig_approve(
        py: Python<'_>,
        account_id: &PyAny,
        instructions: PyObject,
    ) -> PyResult<Self> {
        let account = PyAccountId::extract_id(account_id)?;
        let hash = HashOf::new(&extract_instructions(py, instructions)?);
        Ok(Self(MultisigApprove::new(account, hash).into()))
    }

    /// Build a SetParameter instruction for a built-in chain parameter.
    ///
    /// Use the dotted field names from the chain configuration, for example
    /// `block.max_transactions`. Timing fields are in milliseconds.
    #[staticmethod]
    fn set_parameter(name: &str, value: &PyAny) -> PyResult<Self> {
        if value.is_instance_of::<PyBool>() || !value.is_instance_of::<PyLong>() {
            return Err(PyTypeError::new_err("parameter value must be an integer"));
        }
        let value = value.extract::<u64>()?;
        let limit = || {
            NonZeroU64::new(value)
                .ok_or_else(|| PyValueError::new_err(format!("{name} must be positive")))
        };
        let parameter = match name {
            "sumeragi.block_time_ms" => Parameter::Sumeragi(SumeragiParameter::BlockTimeMs(value)),
            "sumeragi.commit_time_ms" => {
                Parameter::Sumeragi(SumeragiParameter::CommitTimeMs(value))
            }
            "sumeragi.max_clock_drift_ms" => {
                Parameter::Sumeragi(SumeragiParameter::MaxClockDriftMs(value))
            }
            "block.max_transactions" => Parameter::Block(BlockParameter::MaxTransactions(limit()?)),
            "transaction.max_instructions" => {
                Parameter::Transaction(TransactionParameter::MaxInstructions(limit()?))
            }
            "transaction.smart_contract_size" => {
                Parameter::Transaction(TransactionParameter::SmartContractSize(limit()?))
            }
            "smart_contract.fuel" => {
                Parameter::SmartContract(SmartContractParameter::Fuel(limit()?))
            }
            "smart_contract.memory" => {
                Parameter::SmartContract(SmartContractParameter::Memory(limit()?))
            }
            "executor.fuel" => Parameter::Executor(SmartContractParameter::Fuel(limit()?)),
            "executor.memory" => Parameter::Executor(SmartContractParameter::Memory(limit()?)),
            _ => {
                return Err(PyValueError::new_err(format!(
                    "unknown built-in chain parameter: {name}"
                )))
            }
        };
        Ok(Self(InstructionBox::SetParameter(SetParameter(parameter))))
    }

    #[staticmethod]
    /// Create an instruction for registering a new domain.
    fn register_domain(domain_id: &PyAny, metadata: Option<&PyDict>) -> PyResult<PyInstruction> {
        let new_domain_object = NewDomain {
            id: PyDomainId::extract_id(domain_id)?,
            logo: None,
            metadata: metadata::from_dict(metadata)?,
        };
        return Ok(PyInstruction(Register::domain(new_domain_object).into()));
    }

    #[staticmethod]
    /// Create an instruction for registering a new account.
    fn register_account(account_id: &PyAny, metadata: Option<&PyDict>) -> PyResult<PyInstruction> {
        let new_account_object = Account::new(PyAccountId::extract_id(account_id)?)
            .with_metadata(metadata::from_dict(metadata)?);
        return Ok(PyInstruction(Register::account(new_account_object).into()));
    }

    /// Register a definition with the same type and mintability options as NewAssetDefinition.
    #[staticmethod]
    #[pyo3(signature = (asset_definition_id, value_type=None, metadata=None, *, mintable=None))]
    fn register_asset_definition(
        asset_definition_id: &PyAny,
        value_type: Option<&PyAny>,
        metadata: Option<&PyDict>,
        mintable: Option<&PyAny>,
    ) -> PyResult<PyInstruction> {
        let definition =
            PyNewAssetDefinition::new(asset_definition_id, value_type, mintable, None, metadata)?;
        Ok(PyInstruction(
            Register::asset_definition(definition.0).into(),
        ))
    }

    /// Register a Store asset whose value is a metadata dictionary.
    #[staticmethod]
    fn register_store_asset(asset_id: &PyAny, metadata: &PyDict) -> PyResult<Self> {
        let id = PyAssetId::extract_id(asset_id)?;
        let asset = Asset::new(id, AssetValue::Store(metadata::from_dict(Some(metadata))?));
        Ok(Self(Register::asset(asset).into()))
    }

    #[staticmethod]
    // Transfer asset value from one account to another
    fn transfer(
        py: Python<'_>,
        value: PyObject,
        from: &PyAny,
        to: &PyAny,
    ) -> PyResult<PyInstruction> {
        let from = PyAssetId::extract_id(from)?;
        let to = PyAccountId::extract_id(to)?;

        let value = numeric_value(value.as_ref(py))?;

        Ok(PyInstruction(
            Transfer::asset_numeric(from, value, to).into(),
        ))
    }

    #[staticmethod]
    // Mint value to an Asset
    fn mint_asset(py: Python<'_>, value: PyObject, asset_id: &PyAny) -> PyResult<PyInstruction> {
        let value = numeric_value(value.as_ref(py))?;

        Ok(PyInstruction(
            Mint::asset_numeric(value, PyAssetId::extract_id(asset_id)?).into(),
        ))
    }

    #[staticmethod]
    /// Register a role with (permission name, JSON text) pairs.
    fn register_role(
        py: Python<'_>,
        role_id: &str,
        grant_to_account_id: &PyAny,
        permission_tokens: Vec<(&str, &str)>,
    ) -> PyResult<PyInstruction> {
        let mut role = Role::new(
            RoleId::from_str(role_id).map_err(|e| PyValueError::new_err(e.to_string()))?,
            PyAccountId::extract_id(grant_to_account_id)?,
        );
        for token in permission_tokens {
            role = role.add_permission(permission_token(py, token)?);
        }
        Ok(Self(Register::role(role).into()))
    }

    #[staticmethod]
    /// Create an instruction for unregistering a role.
    fn unregister_role(role_id: &str) -> PyResult<PyInstruction> {
        return Ok(PyInstruction(
            Unregister::role(
                RoleId::from_str(role_id).map_err(|e| PyValueError::new_err(e.to_string()))?,
            )
            .into(),
        ));
    }
    #[staticmethod]
    /// Create an instruction for granting a role to an account.
    fn grant_role(role_id: &str, account_id: &PyAny) -> PyResult<PyInstruction> {
        return Ok(PyInstruction(
            Grant::account_role(
                RoleId::from_str(role_id).map_err(|e| PyValueError::new_err(e.to_string()))?,
                PyAccountId::extract_id(account_id)?,
            )
            .into(),
        ));
    }

    #[staticmethod]
    /// Remove a role assignment without deleting the role.
    fn revoke_role(role_id: &str, account_id: &PyAny) -> PyResult<Self> {
        let role = RoleId::from_str(role_id).map_err(|e| PyValueError::new_err(e.to_string()))?;
        let account = PyAccountId::extract_id(account_id)?;
        Ok(Self(Revoke::account_role(role, account).into()))
    }

    #[staticmethod]
    /// Grant a (permission name, JSON text) pair directly to an account.
    fn grant_permission(
        py: Python<'_>,
        permission: (&str, &str),
        account_id: &PyAny,
    ) -> PyResult<Self> {
        let account = PyAccountId::extract_id(account_id)?;
        Ok(Self(
            Grant::account_permission(permission_token(py, permission)?, account).into(),
        ))
    }

    #[staticmethod]
    /// Revoke a direct grant. Role membership is unaffected.
    fn revoke_permission(
        py: Python<'_>,
        permission: (&str, &str),
        account_id: &PyAny,
    ) -> PyResult<Self> {
        let account = PyAccountId::extract_id(account_id)?;
        Ok(Self(
            Revoke::account_permission(permission_token(py, permission)?, account).into(),
        ))
    }

    #[staticmethod]
    /// Add a (permission name, JSON text) pair to a role.
    fn grant_role_permission(
        py: Python<'_>,
        permission: (&str, &str),
        role_id: &str,
    ) -> PyResult<Self> {
        let role = RoleId::from_str(role_id).map_err(|e| PyValueError::new_err(e.to_string()))?;
        Ok(Self(
            Grant::role_permission(permission_token(py, permission)?, role).into(),
        ))
    }

    #[staticmethod]
    /// Remove a permission from a role without changing membership.
    fn revoke_role_permission(
        py: Python<'_>,
        permission: (&str, &str),
        role_id: &str,
    ) -> PyResult<Self> {
        let role = RoleId::from_str(role_id).map_err(|e| PyValueError::new_err(e.to_string()))?;
        Ok(Self(
            Revoke::role_permission(permission_token(py, permission)?, role).into(),
        ))
    }
}

pub fn register_items(_py: Python<'_>, module: &PyModule) -> PyResult<()> {
    module.add_class::<PyInstruction>()?;
    Ok(())
}
