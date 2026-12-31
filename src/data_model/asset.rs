// Copyright contributors to Hyperledger Iroha.
// SPDX-License-Identifier: Apache-2.0

use rust_decimal::{prelude::FromPrimitive, Decimal};

use iroha_data_model::asset::{
    Asset, AssetDefinition, AssetDefinitionId, AssetId, AssetType, AssetValue, Mintable,
    NewAssetDefinition,
};
use iroha_primitives::numeric::{Numeric, NumericSpec};

use pyo3::{
    exceptions::{PyTypeError, PyValueError},
    prelude::*,
    types::{PyBool, PyDict, PyFloat, PyLong, PyTuple},
};

use super::account::PyAccountId;
use crate::{data_model::PyMirror, mirror_fieldless_enum, mirror_struct};

mirror_struct! {
    /// ID of asset definition, e.g. asset#domain
    #[derive(PartialEq, Eq, PartialOrd, Ord, Hash)]
    AssetDefinitionId
}

#[pymethods]
impl PyAssetDefinitionId {
    #[new]
    fn new(name: &str, domain: &str) -> PyResult<Self> {
        let name = name
            .parse()
            .map_err(|e| PyValueError::new_err(format!("Invalid AssetDefinitionId name: {e}")))?;
        let domain = domain
            .parse()
            .map_err(|e| PyValueError::new_err(format!("Invalid Domain name: {e}")))?;
        Ok(Self(AssetDefinitionId::new(domain, name)))
    }

    #[getter]
    fn get_name(&self) -> &str {
        self.0.name().as_ref()
    }

    #[setter]
    fn set_name(&mut self, name: &str) -> PyResult<()> {
        self.0.name = name
            .parse()
            .map_err(|e| PyValueError::new_err(format!("Invalid AssetDefinitionId name: {e}")))?;
        Ok(())
    }

    #[getter]
    fn get_domain(&self) -> &str {
        self.0.domain().name().as_ref()
    }

    #[setter]
    fn set_domain(&mut self, name: &str) -> PyResult<()> {
        self.0.domain.name = name
            .parse()
            .map_err(|e| PyValueError::new_err(format!("Invalid Domain name: {e}")))?;
        Ok(())
    }
}

mirror_struct! {
    /// Asset definition, repesenting existence of
    /// a particular type of asset on the blockchain.
    ///
    /// By analogy to fiat currency, AssetDefinition would
    /// be e.g. USD as a fiat currency, while an Asset is a
    /// USD balance of a particular person
    ///
    /// Please note that for registering a new asset definition
    /// you should use NewAssetDefinition rather than this class
    AssetDefinition
}

#[pymethods]
impl PyAssetDefinition {
    #[getter]
    fn get_id(&self) -> PyAssetDefinitionId {
        self.0.id.clone().into()
    }

    #[getter]
    fn get_metadata(&self, py: Python<'_>) -> PyResult<Py<PyDict>> {
        super::metadata::to_dict(py, &self.0.metadata)
    }

    #[getter]
    fn get_type(&self) -> PyAssetType {
        self.0.type_.into()
    }

    #[getter]
    fn get_mintable(&self) -> PyMintable {
        self.0.mintable.into()
    }

    #[getter]
    fn get_logo(&self) -> Option<&str> {
        self.0.logo.as_ref().map(|logo| logo.as_ref())
    }

    #[getter]
    fn get_owned_by(&self) -> PyAccountId {
        self.0.owned_by.clone().into()
    }
}

fn definition_type(value: &PyAny) -> PyResult<AssetType> {
    if let Ok(typed) = value.extract::<PyAssetType>() {
        return Ok(typed.into());
    }
    let text = value
        .extract::<&str>()
        .map_err(|_| PyTypeError::new_err("value_type must be an AssetType or a string"))?;
    match text {
        "q" => Ok(AssetType::Numeric(NumericSpec::integer())),
        _ => text.parse().map_err(|_| {
            PyValueError::new_err(
                "Invalid value_type. Expected q, Numeric, Numeric(scale) or Store",
            )
        }),
    }
}

fn definition_mintability(value: &PyAny) -> PyResult<Mintable> {
    if let Ok(typed) = value.extract::<PyMintable>() {
        return Ok(typed.into());
    }
    match value.extract::<bool>() {
        Ok(true) => Ok(Mintable::Infinitely),
        Ok(false) => Ok(Mintable::Not),
        Err(_) => Err(PyTypeError::new_err("mintable must be a Mintable or bool")),
    }
}

mirror_struct! {
    /// Define an integer quantity with unlimited minting by default.
    /// value_type accepts an AssetType or "q", "Numeric", "Numeric(scale)" or "Store".
    /// mintable accepts True, False or a Mintable member, including Mintable.ONCE.
    NewAssetDefinition
}

#[pymethods]
impl PyNewAssetDefinition {
    #[new]
    pub(crate) fn new(
        py: Python<'_>,
        id: PyObject,
        value_type: Option<&PyAny>,
        mintable: Option<&PyAny>,
        logo: Option<String>,
        metadata: Option<&PyDict>,
    ) -> PyResult<Self> {
        let id = if let Ok(defn_id) = id.extract::<PyAssetDefinitionId>(py) {
            defn_id.into()
        } else if let Ok(str_id) = id.extract::<&str>(py) {
            str_id
                .parse()
                .map_err(|e| PyValueError::new_err(format!("Invalid AssetDefinition id: {e}")))?
        } else {
            return Err(PyValueError::new_err(
                "Invalid AssetDefinition id, expected AssetDefinitionId or a string",
            ));
        };
        let value_type = value_type
            .map(definition_type)
            .transpose()?
            .unwrap_or_else(|| AssetType::Numeric(NumericSpec::integer()));
        let mut new_definition = AssetDefinition::new(id, value_type);
        if let Some(mintable) = mintable {
            new_definition.mintable = definition_mintability(mintable)?;
        }
        if let Some(logo) = logo {
            let logo = logo
                .parse()
                .map_err(|e| PyValueError::new_err(format!("Invalid IPFS path: {e}")))?;
            new_definition.logo = Some(logo);
        }
        new_definition.metadata = super::metadata::from_dict(metadata)?;
        Ok(Self(new_definition))
    }

    #[getter]
    fn get_id(&self) -> PyAssetDefinitionId {
        self.0.id.clone().into()
    }

    #[setter]
    fn set_id(&mut self, py: Python<'_>, id: PyObject) -> PyResult<()> {
        if let Ok(s) = id.extract::<&str>(py) {
            self.0.id = s
                .parse()
                .map_err(|e| PyValueError::new_err(format!("Invalid AssetDefinition: {e}")))?;
        } else {
            self.0.id = id.extract::<PyAssetDefinitionId>(py)?.into();
        }
        Ok(())
    }

    #[getter]
    fn get_metadata(&self, py: Python<'_>) -> PyResult<Py<PyDict>> {
        super::metadata::to_dict(py, &self.0.metadata)
    }

    #[getter]
    fn get_type(&self) -> PyAssetType {
        self.0.type_.into()
    }

    #[setter]
    fn set_type(&mut self, new: &PyAny) -> PyResult<()> {
        self.0.type_ = definition_type(new)?;
        Ok(())
    }

    #[getter]
    fn get_mintable(&self) -> PyMintable {
        self.0.mintable.into()
    }

    #[setter]
    fn set_mintable(&mut self, new: &PyAny) -> PyResult<()> {
        self.0.mintable = definition_mintability(new)?;
        Ok(())
    }

    #[getter]
    fn get_logo(&self) -> Option<&str> {
        self.0.logo.as_ref().map(|logo| logo.as_ref())
    }

    #[setter]
    fn set_logo(&mut self, new: Option<String>) -> PyResult<()> {
        self.0.logo = new
            .map(|path| {
                path.parse()
                    .map_err(|e| PyValueError::new_err(format!("Malformed IPFS path: {e}")))
            })
            .transpose()?;
        Ok(())
    }
}

mirror_struct! {
    /// AssetId, comprised of AssetDefinitionId
    /// and particular Asset it belongs to
    #[derive(PartialEq, Eq, PartialOrd, Ord, Hash)]
    AssetId
}

#[pymethods]
impl PyAssetId {
    #[new]
    fn new(definition_id: PyAssetDefinitionId, account_id: PyAccountId) -> PyResult<Self> {
        Ok(Self(AssetId::new(definition_id.into(), account_id.into())))
    }

    #[getter]
    fn get_definition_id(&self) -> PyAssetDefinitionId {
        self.0.definition.clone().into()
    }

    #[setter]
    fn set_definition_id(&mut self, definition_id: PyAssetDefinitionId) {
        self.0.definition = definition_id.into()
    }

    #[getter]
    fn get_account_id(&self) -> PyAccountId {
        self.0.account.clone().into()
    }

    #[setter]
    fn set_account_id(&mut self, account_id: PyAccountId) {
        self.0.account = account_id.into()
    }
}

mirror_struct! {
    /// Asset balance belonging to an account
    Asset
}

// Read Decimal's coefficient without a float conversion or any arithmetic
// under Python's current decimal context. Numeric::try_new checks the final
// 96-bit limit. At most 29 decimal digits can fit, even after adding zeros.
fn decimal_parts(value: &PyAny) -> PyResult<(u128, u32)> {
    let invalid = || {
        PyValueError::new_err(
            "Expected finite non-negative Decimal, 96-bit mantissa and scale up to 28",
        )
    };
    let (sign, digits, exponent): (u8, &PyTuple, i64) = value
        .call_method0("as_tuple")?
        .extract()
        .map_err(|_| invalid())?;
    if digits.len() > 29 || exponent < -28 {
        return Err(invalid());
    }

    let mut mantissa = 0_u128;
    for digit in digits.iter() {
        let digit = digit.extract::<u8>()?;
        if digit > 9 {
            return Err(invalid());
        }
        mantissa = mantissa * 10 + u128::from(digit);
    }
    if sign != 0 && mantissa != 0 {
        return Err(invalid());
    }
    if exponent <= 0 {
        return Ok((mantissa, (-exponent) as u32));
    }
    if mantissa == 0 {
        return Ok((0, 0));
    }
    // Check before exponentiation. Decimal supports very large exponents.
    if exponent > 29 - digits.len() as i64 {
        return Err(invalid());
    }
    Ok((mantissa * 10_u128.pow(exponent as u32), 0))
}

pub(crate) fn numeric_value(value: &PyAny) -> PyResult<Numeric> {
    if value.is_instance_of::<PyBool>() {
        return Err(PyTypeError::new_err("Amount must not be a boolean"));
    }
    let (mantissa, scale) = if value.is_instance_of::<PyLong>() {
        let mantissa = value.extract::<u128>().map_err(|_| {
            PyValueError::new_err("Amount must be a non-negative integer that fits in 96 bits")
        })?;
        (mantissa, 0)
    } else if !value.is_instance_of::<PyFloat>()
        && value.is_instance(value.py().import("decimal")?.getattr("Decimal")?)?
    {
        decimal_parts(value)?
    } else {
        let number = value.extract::<f64>()?;
        let decimal = Decimal::from_f64(number)
            .filter(|_| number >= 0.)
            .ok_or_else(|| PyValueError::new_err("Amount must be a finite, non-negative number"))?;
        (decimal.mantissa() as u128, decimal.scale())
    };
    Numeric::try_new(mantissa, scale)
        .map_err(|err| PyValueError::new_err(format!("Invalid amount: {err}")))
}

fn asset_value(py: Python<'_>, value: PyObject) -> PyResult<AssetValue> {
    if let Ok(dict) = value.extract::<&PyDict>(py) {
        Ok(AssetValue::Store(super::metadata::from_dict(Some(dict))?))
    } else {
        Ok(AssetValue::Numeric(numeric_value(value.as_ref(py))?))
    }
}

#[pymethods]
impl PyAsset {
    #[new]
    fn new(py: Python<'_>, id: PyAssetId, value: PyObject) -> PyResult<Self> {
        let value = asset_value(py, value)?;
        Ok(Self(Asset::new(id.0, value)))
    }

    #[getter]
    fn get_id(&self) -> PyAssetId {
        self.0.id.clone().into()
    }

    #[setter]
    fn set_id(&mut self, id: PyAssetId) {
        self.0.id = id.into()
    }

    #[getter]
    fn get_value(&self, py: Python<'_>) -> PyResult<Py<PyAny>> {
        match &self.0.value {
            AssetValue::Numeric(n) => {
                let quantity =
                    Decimal::from_i128_with_scale(n.mantissa() as i128, n.scale()).into_py(py);
                Ok(quantity.into())
            }
            AssetValue::Store(v) => Ok(super::metadata::to_dict(py, v)?.into()),
        }
    }

    #[setter]
    fn set_value(&mut self, py: Python<'_>, value: PyObject) -> PyResult<()> {
        self.0.value = asset_value(py, value)?;
        Ok(())
    }
}

#[pyclass(name = "AssetType")]
#[derive(Clone, derive_more::From, derive_more::Into, derive_more::Deref)]
pub struct PyAssetType(pub AssetType);

#[pymethods]
impl PyAssetType {
    #[staticmethod]
    fn numeric_unconstrained() -> PyResult<Self> {
        Ok(Self(AssetType::Numeric(NumericSpec::unconstrained())))
    }
    #[staticmethod]
    fn numeric_fractional(scale: u32) -> PyResult<Self> {
        Ok(Self(AssetType::Numeric(NumericSpec::fractional(scale))))
    }
    #[staticmethod]
    fn store() -> PyResult<Self> {
        Ok(Self(AssetType::Store))
    }

    fn __repr__(&self) -> String {
        format!("{:?}", self.0)
    }
}

impl PyMirror for AssetType {
    type Mirror = PyAssetType;

    fn mirror(self) -> PyResult<Self::Mirror> {
        Ok(PyAssetType(self))
    }
}

mirror_fieldless_enum! {
    /// Various modes controlling asset mintability
    Mintable;
    Infinitely, Once, Not
}

pub fn register_items(_py: Python<'_>, module: &PyModule) -> PyResult<()> {
    module.add_class::<PyAssetDefinitionId>()?;
    module.add_class::<PyAssetDefinition>()?;
    module.add_class::<PyNewAssetDefinition>()?;
    module.add_class::<PyAssetId>()?;
    module.add_class::<PyAsset>()?;
    module.add_class::<PyAssetType>()?;
    module.add_class::<PyMintable>()?;
    Ok(())
}
