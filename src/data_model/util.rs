// Copyright contributors to Hyperledger Iroha.
// SPDX-License-Identifier: Apache-2.0

#[macro_export]
macro_rules! mirror_fieldless_enum {
    (
        $(#[$outer:meta])*
        $name:ty;
        $($field:ident),*
    ) => {
        paste::paste! {
            #[pyclass(rename_all = "UPPERCASE", name = "" $name "")]
            #[derive(Clone, Copy, Debug)]
            $(#[$outer])*
            enum [<Py $name>] {
                $($field),*
            }

            impl From<$name> for [<Py $name>] {
                fn from(value: $name) -> Self {
                    match value {
                        $(
                            $name::$field => Self::$field
                        ),*
                    }
                }
            }

            impl Into<$name> for [<Py $name>] {
                fn into(self) -> $name {
                    match self {
                        $(
                            Self::$field => $name::$field
                        ),*
                    }
                }
            }
        }
    };
}

#[macro_export]
macro_rules! mirror_struct {
    (
        $(#[$outer:meta])*
        $name:ty
    ) => {
        paste::paste! {
            #[pyclass(name = "" $name "")]
            #[derive(Clone, derive_more::From, derive_more::Into, derive_more::Deref)]
            $(#[$outer])*
            pub struct [<Py $name>](pub $name);

            impl crate::data_model::PyMirror for $name {
                type Mirror = [<Py $name>];

                fn mirror(self) -> PyResult<Self::Mirror> {
                    Ok([<Py $name>](self))
                }
            }

            #[pymethods]
            impl [<Py $name>] {
                fn __repr__(&self) -> String {
                    format!("{:?}", self.0)
                }

                fn __str__(&self) -> String {
                    format!("{}", self.0)
                }
            }
        }
    };
}

/// Accept either a typed ID or its canonical text. IDs have mutable fields,
/// so give them value equality without making them hashable in Python.
macro_rules! id_methods {
    ($wrapper:ident, $id:ty, $label:literal) => {
        impl $wrapper {
            pub(crate) fn extract_id(value: &pyo3::PyAny) -> pyo3::PyResult<$id> {
                if let Ok(id) = value.extract::<pyo3::PyRef<Self>>() {
                    return Ok(id.0.clone());
                }
                Self::from_string(value.extract()?).map(|id| id.0)
            }
        }

        #[pyo3::pymethods]
        impl $wrapper {
            #[staticmethod]
            fn from_string(text: &str) -> pyo3::PyResult<Self> {
                text.parse().map(Self).map_err(|err| {
                    pyo3::exceptions::PyValueError::new_err(format!("Invalid {} ID: {err}", $label))
                })
            }

            fn __eq__(&self, other: &Self) -> bool {
                self.0 == other.0
            }
        }
    };
}

pub(crate) use id_methods;
