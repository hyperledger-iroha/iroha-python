// Copyright contributors to Hyperledger Iroha.
// SPDX-License-Identifier: Apache-2.0

//! Conversion between Python dictionaries and Iroha 2 metadata.
use iroha_data_model::prelude::{Metadata, Name};
use iroha_primitives::json::Json;
use pyo3::{exceptions::PyValueError, prelude::*, types::PyDict};

pub(crate) fn from_dict(values: Option<&PyDict>) -> PyResult<Metadata> {
    let mut metadata = Metadata::default();
    let Some(values) = values else {
        return Ok(metadata);
    };
    let py = values.py();
    let json = py.import("json")?;
    let options = PyDict::new(py);
    options.set_item("allow_nan", false)?;
    options.set_item("sort_keys", true)?;
    for (key, value) in values.iter() {
        let key = key
            .extract::<&str>()?
            .parse::<Name>()
            .map_err(|err| PyValueError::new_err(format!("Invalid metadata key: {err}")))?;
        let encoded = json.call_method("dumps", (value,), Some(options))?;
        let entry = encoded.extract::<&str>()?.parse::<Json>().map_err(|err| {
            PyValueError::new_err(format!("Invalid metadata value for {key}: {err}"))
        })?;
        // Python considers some large integers equal to their floating-point
        // conversion. Compare sorted JSON as well to preserve number types,
        // while retaining the value check for tuples and non-string object keys.
        let restored = json.call_method1("loads", (entry.get(),))?;
        if !restored.eq(value)?
            || !json
                .call_method("dumps", (restored,), Some(options))?
                .eq(encoded)?
        {
            return Err(PyValueError::new_err(format!(
                "Metadata value for {key} cannot be represented losslessly as JSON"
            )));
        }
        metadata.insert(key, entry);
    }
    Ok(metadata)
}

pub(crate) fn to_dict(py: Python<'_>, metadata: &Metadata) -> PyResult<Py<PyDict>> {
    let values = PyDict::new(py);
    let loads = py.import("json")?.getattr("loads")?;
    for (key, value) in metadata.iter() {
        values.set_item(key.as_ref(), loads.call1((value.get(),))?)?;
    }
    Ok(values.into())
}
