//! AURIONS shared contracts for model ecosystem

use serde::{Deserialize, Serialize};
use chrono::{DateTime, Utc};
use std::collections::HashMap;

#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq)]
pub enum ModelType {
    LargeLanguage, SmallLanguage, Reasoning, Vision, Audio,
    Multimodal, Mathematical, Scientific, Predictive,
    Classification, Embedding, Retrieval, Coding,
    ReinforcementLearning, Specialized, Internal, Unknown,
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq)]
pub enum ModelProvider {
    OpenAI, Anthropic, Google, Meta, HuggingFace,
    Local, OnPremise, InternalTraining, OpenRouter,
    Custom,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ModelCapability {
    pub task: String,
    pub demonstrated_score: f32,
    pub reliability: f32,
    pub resource_cost: f32,
    pub supported_modalities: Vec<String>,
    pub last_benchmarked: DateTime<Utc>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ModelDescriptor {
    pub model_id: String,
    pub name: String,
    pub model_type: ModelType,
    pub provider: ModelProvider,
    pub endpoint: Option<String>,
    pub capabilities: Vec<ModelCapability>,
    pub registered_at: DateTime<Utc>,
    pub status: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ModelEcosystemState {
    pub registered_count: usize,
    pub healthy_count: usize,
    pub model_ids: Vec<String>,
    pub overall_health: f32,
}

impl Default for ModelEcosystemState {
    fn default() -> Self {
        Self {
            registered_count: 0,
            healthy_count: 0,
            model_ids: Vec::new(),
            overall_health: 1.0,
        }
    }
}
