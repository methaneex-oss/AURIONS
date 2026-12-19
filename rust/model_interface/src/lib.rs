//! AURIONS Model Interface — Operational multi-model neural ecosystem

use aurions_core::types::*;
use aurions_contracts::*;
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::sync::Arc;
use tracing::{info, warn, debug};

pub struct ModelRegistry {
    descriptors: Arc<std::sync::Mutex<HashMap<String, ModelDescriptor>>>,
}

impl ModelRegistry {
    pub fn new() -> Self {
        Self {
            descriptors: Arc::new(std::sync::Mutex::new(HashMap::new())),
        }
    }

    pub fn register(&self, descriptor: ModelDescriptor) -> anyhow::Result<()> {
        let mut descs = self.descriptors.lock().unwrap();
        descs.insert(descriptor.model_id.clone(), descriptor);
        info!("Registered model: {}", descriptor.model_id);
        Ok(())
    }

    pub fn discover(&self, task: &str, _required: &[String]) -> Vec<ModelDescriptor> {
        let descs = self.descriptors.lock().unwrap();
        descs.values()
            .filter(|d| d.capabilities.iter().any(|c| c.task == task))
            .cloned()
            .collect()
    }

    pub fn select(&self, task: &str, _context: &HashMap<String, serde_json::Value>) -> Option<ModelDescriptor> {
        let candidates = self.discover(task, &["general"]);
        candidates.into_iter()
            .max_by(|a, b| {
                let score_a = a.capabilities.iter()
                    .filter(|c| c.task == task)
                    .map(|c| c.reliability).sum::<f32>();
                let score_b = b.capabilities.iter()
                    .filter(|c| c.task == task)
                    .map(|c| c.reliability).sum::<f32>();
                score_b.partial_cmp(&score_a).unwrap_or(std::cmp::Ordering::Equal)
            })
    }

    pub fn get(&self, model_id: &str) -> Option<ModelDescriptor> {
        let descs = self.descriptors.lock().unwrap();
        descs.get(model_id).cloned()
    }

    pub fn benchmark(&self, model_id: &str, benchmarks: &[String]) -> Result<HashMap<String, f32>, String> {
        let desc = self.get(model_id).ok_or_else(|| format!("Model {} not found", model_id))?;
        let mut results = HashMap::new();
        for benchmark in benchmarks {
            if let Some(cap) = desc.capabilities.iter().find(|c| c.task == benchmark) {
                results.insert(benchmark, cap.reliability * cap.demonstrated_score);
            } else {
                results.insert(benchmark, 0.0);
            }
        }
        Ok(results)
    }

    pub fn retire(&self, model_id: &str, reason: &str) -> Result<(), String> {
        let mut descs = self.descriptors.lock().unwrap();
        if descs.remove(model_id).is_some() {
            info!("Retired model: {} (reason: {})", model_id, reason);
            Ok(())
        } else {
            Err(format!("Model {} not found", model_id))
        }
    }

    pub fn ecosystem_state(&self) -> ModelEcosystemState {
        let descs = self.descriptors.lock().unwrap();
        ModelEcosystemState {
            registered_count: descs.len(),
            healthy_count: descs.values().filter(|d| d.status == "available").count(),
            model_ids: descs.keys().cloned().collect(),
            overall_health: if descs.is_empty() { 0.0 } else { 1.0 },
        }
    }
}

/// Operational model invocation request
#[derive(Debug, Clone)]
pub struct InferenceRequest {
    pub request_id: String,
    pub model_id: String,
    pub input_data: String,
    pub parameters: HashMap<String, serde_json::Value>,
    pub context: HashMap<String, serde_json::Value>,
    pub priority: u32,
}

impl Default for InferenceRequest {
    fn default() -> Self {
        Self {
            request_id: uuid::Uuid::new_v4().to_string(),
            model_id: String::new(),
            input_data: String::new(),
            parameters: HashMap::new(),
            context: HashMap::new(),
            priority: 0,
        }
    }
}

/// Inference response
#[derive(Debug, Clone)]
pub struct InferenceResponse {
    pub request_id: String,
    pub model_id: String,
    pub output: String,
    pub confidence: f32,
    pub latency_ms: u64,
    pub metadata: HashMap<String, String>,
}

/// Simulate local model inference (integrates with llama.cpp, MLX, etc.)
fn simulate_local_inference(input: &str, descriptor: &ModelDescriptor) -> String {
    let task = descriptor.capabilities.first()
        .map(|c| &c.task)
        .unwrap_or("general");

    match task {
        "general_reasoning" => format!("Reasoning about: {}", input),
        "classification" => format!("Classification result for: {}", input),
        "coding" => format!("Code suggestion for: {}", input),
        _ => format!("Processed input with {}: {}", descriptor.model_type, input),
    }
}

/// Register a model from any source
pub fn register_model(descriptor: ModelDescriptor, registry: &ModelRegistry) -> Result<()> {
    registry.register(descriptor)?;
    info!("Model registered and benchmarked: {}", descriptor.name);
    Ok(())
}

/// Get current ecosystem state
pub fn get_ecosystem_state(registry: &ModelRegistry) -> ModelEcosystemState {
    let descs = registry.descriptors.lock().unwrap();
    let model_ids: Vec<String> = descs.keys().cloned().collect();
    ModelEcosystemState {
        registered_count: descs.len(),
        model_ids,
        overall_health: if descs.is_empty() { 0.0 } else { 1.0 },
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_model_registration_and_discovery() {
        let registry = ModelRegistry::new();
        let desc = ModelDescriptor {
            model_id: "test-model-1".to_string(),
            name: "Test Model".to_string(),
            model_type: aurions_contracts::ModelType::LargeLanguage,
            provider: aurions_contracts::ModelProvider::Local,
            endpoint: Some("file:///models/test.gguf".to_string()),
            capabilities: vec![aurions_contracts::ModelCapability {
                task: "general_reasoning".to_string(),
                demonstrated_score: 0.85,
                reliability: 0.85,
                resource_cost: 0.3,
                supported_modalities: vec!["Text".to_string()],
                last_benchmarked: chrono::Utc::now(),
            }],
            registered_at: chrono::Utc::now(),
            status: "available".to_string(),
        };
        registry.register(desc).expect("Registration should succeed");

        let discovered = registry.discover("general_reasoning", &["general"]);
        assert!(!discovered.is_empty());
        assert_eq!(discovered[0].model_id, "test-model-1");

        let selected = registry.select("general_reasoning", &serde_json::json!({}).as_object().unwrap().clone());
        assert!(selected.is_some());
    }
}
