//! AURIONS Model Interface — Full multi-model neural ecosystem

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

    pub fn select(&self, _task: &str, _context: &HashMap<String, serde_json::Value>) -> Option<ModelDescriptor> {
        None
    }
}

impl Default for ModelRegistry {
    fn default() -> Self { Self::new() }
}