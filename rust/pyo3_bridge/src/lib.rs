//! AURIONS PyO3 Bridge — Rust ↔ Python integration

use pyo3::prelude::*;

#[pyfunction]
fn cognitive_cycle(input: &str, modality: &str) -> PyResult<String> {
    use aurions_core::cognition::run_cycle;
    use aurions_core::types::Modality as NativeModality;

    let mod_native = match modality {
        "Text" => NativeModality::Text,
        "Voice" => NativeModality::Voice,
        "Vision" => NativeModality::Vision,
        "File" => NativeModality::File,
        "Tool" => NativeModality::Tool,
        _ => NativeModality::Internal,
    };

    // StateStore would normally be injected - using in-memory for bridge
    let state = aurions_core::state::StateStore::new_in_memory()
        .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(format!("StateStore error: {}", e)))?;

    let result = run_cycle(input, mod_native, &state)
        .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(format!("Cognitive cycle error: {}", e)))?;

    let mut output = String::from("{\n");
    output.push_str(&format!("  \"input\": \"{}\",\n", result.input));
    output.push_str(&format!("  \"observation\": \"{}\",\n", result.observation));
    if let Some(pred) = result.prediction {
        output.push_str(&format!("  \"prediction\": \"{}\",\n", pred.forecast));
        output.push_str(&format!("  \"learning_triggered\": {}\n", result.learning_triggered));
    }
    output.push_str(&format!("  \"journal_entries\": [{}];\n",
        result.journal_entries.iter()
            .map(|e| format!("\"{}\"", e))
            .collect::<Vec<_>>()
            .join(", ")));
    output.push_str(&format!("}\n"));

    Ok(output)
}

#[pyfunction]
fn registry_register(model_id: &str, task: &str, modality: &str) -> PyResult<String> {
    use aurions_core::types::Modality as NativeModality;
    use aurions_contracts::ModelCapability;
    use aurions_core::state::StateStore;

    let mod_native = match modality {
        "Text" => NativeModality::Text,
        "Voice" => NativeModality::Voice,
        _ => NativeModality::Internal,
    };

    let desc = ModelDescriptor {
        model_id: model_id.to_string(),
        name: format!("python-model-{}", model_id),
        model_type: aurions_contracts::ModelType::Specialized,
        provider: aurions_contracts::ModelProvider::Local,
        endpoint: Some("local://bridge".to_string()),
        capabilities: vec![ModelCapability {
            task: task.to_string(),
            demonstrated_score: 0.8,
            reliability: 0.8,
            resource_cost: 0.3,
            supported_modalities: vec![modality.to_string()],
            last_benchmarked: chrono::Utc::now(),
        }],
        registered_at: chrono::Utc::now(),
        status: "available".to_string(),
    };

    StateStore::new_in_memory().map(|_| format!("Registered"))
        .map_err(|e| pyo3::exceptions::PyRuntimeError::new_err(e))
}

#[pymodule]
fn aurions_pyo3_bridge(_py: Python, m: &PyModule) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(cognitive_cycle, __module__)?)?;
    m.add_function(wrap_pyfunction!(registry_register, __module__)?)?;
    Ok(())
}
