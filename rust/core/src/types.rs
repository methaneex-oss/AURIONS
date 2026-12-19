//! Core types for AURIONS native cognitive architecture

use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use uuid::Uuid;
use chrono::{DateTime, Utc};
use aurions_contracts::{ModelCapability, ModelDescriptor, ModelEcosystemState, ModelProvider, ModelType};

pub type CognitiveId = Uuid;

/// AURIONS persistent cognitive state — survives without external models
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CognitiveState {
    pub identity: AgentIdentity,
    pub self_state: SelfState,
    pub memory: MemoryState,
    pub experience: ExperienceState,
    pub knowledge: KnowledgeState,
    pub capabilities: CapabilityState,
    pub version: String,
    pub last_revised: DateTime<Utc>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct AgentIdentity {
    pub id: CognitiveId,
    pub name: String,
    pub created_at: DateTime<Utc>,
    pub version: String,
    pub state_hash: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SelfState {
    pub current_activity: Option<String>,
    pub active_goals: Vec<Goal>,
    pub capability_states: HashMap<String, CapabilityStatus>,
    pub health: f32,
    pub workload: f32,
    pub reliability_estimate: f32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Goal {
    pub id: CognitiveId,
    pub description: String,
    pub priority: f32,
    pub deadline: Option<DateTime<Utc>>,
    pub status: GoalStatus,
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub enum GoalStatus { Pending, Active, Completed, Failed, Deferred }

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq)]
pub enum CapabilityStatus { Available, Active, Degraded, Unavailable }

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CapabilityState {
    pub registered: Vec<CapabilityDescriptor>,
    pub active: HashMap<String, CapabilityStatus>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct CapabilityDescriptor {
    pub name: String,
    pub description: String,
    pub input_types: Vec<Modality>,
    pub output_types: Vec<Modality>,
    pub reliability: Confidence,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct MemoryState {
    pub episodic: Vec<ExperienceEntry>,
    pub semantic: Vec<Belief>,
    pub procedural: Vec<Skill>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ExperienceState {
    pub entries: Vec<ExperienceEntry>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct KnowledgeState {
    pub beliefs: Vec<Belief>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct ExperienceEntry {
    pub id: CognitiveId,
    pub content: String,
    pub modality: Modality,
    pub prediction_error: f32,
    pub confidence: Confidence,
    pub provenance: Provenance,
    pub timestamp: DateTime<Utc>,
    pub consolidation_score: f32,
    pub emotional_weight: f32,
    // Learning record with 10 evaluation dimensions
    pub learning_record: Option<LearningRecord>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LearningRecord {
    // 1. What was learned?
    pub learned_content: String,
    // 2. Which model or source contributed the information?
    pub source_model: String,
    // 3. What evidence supports the information?
    pub evidence: Vec<String>,
    // 4. Was the information independently validated?
    pub independently_validated: bool,
    // 5. Did other models agree or disagree? (1.0 = full agreement, -1.0 = contradiction)
    pub cross_model_agreement: f32,
    // 6. What assumptions were involved?
    pub assumptions: Vec<String>,
    // 7. Under what circumstances is the information applicable?
    pub applicability_conditions: String,
    // 8. Can the knowledge be generalized? (0.0 = not generalizable, 1.0 = fully generalizable)
    pub generalizability_score: f32,
    // 9. Does it contradict existing knowledge?
    pub contradicts_existing: bool,
    // 10. How should it influence future reasoning and behaviour?
    pub influence_on_reasoning: String,
    // Additional metadata
    pub metadata: HashMap<String, String>,
    // Timestamp for tracking
    pub timestamp: chrono::DateTime<Utc>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Belief {
    pub id: CognitiveId,
    pub proposition: String,
    pub confidence: Confidence,
    pub support_evidence: Vec<CognitiveId>,
    pub contradict_evidence: Vec<CognitiveId>,
    pub provenance: Provenance,
    pub stability: f32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Skill {
    pub id: CognitiveId,
    pub pattern: String,
    pub usage_count: u32,
    pub success_rate: f32,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Provenance {
    pub source: String,
    pub timestamp: DateTime<Utc>,
    pub confidence: Confidence,
    pub modality: Modality,
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq)]
pub struct Confidence(pub f32);

impl Confidence {
    pub fn new(value: f32) -> Self { Self(value.clamp(0.0, 1.0)) }
    pub fn value(&self) -> f32 { self.0 }
}

#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq)]
pub enum Modality { Text, Voice, Vision, File, Tool, Internal }

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Prediction {
    pub id: CognitiveId,
    pub forecast: String,
    pub confidence: Confidence,
    pub horizon_seconds: i64,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Action {
    pub id: CognitiveId,
    pub capability: String,
    pub parameters: HashMap<String, serde_json::Value>,
    pub confidence: Confidence,
}

impl Default for AgentIdentity {
    fn default() -> Self {
        Self {
            id: Uuid::new_v4(),
            name: "AURIONS".to_string(),
            created_at: Utc::now(),
            version: env!("CARGO_PKG_VERSION").to_string(),
            state_hash: String::new(),
        }
    }
}

/// Cognitive phase for journaling
#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq)]
pub enum CognitivePhase {
    Perception, Representation, WorkingMemory, GlobalWorkspace,
    Prediction, ReasoningDecision, Action, OutcomeEvaluation, Learning,
}

/// System 1 (fast) vs System 2 (slow) processing
#[derive(Debug, Clone, Copy, Serialize, Deserialize, PartialEq)]
pub enum ProcessMode { Fast, Slow }

/// Journal entry for event-sourced continuity
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct JournalEntry {
    pub id: CognitiveId,
    pub phase: CognitivePhase,
    pub process_mode: ProcessMode,
    pub content: String,
    pub metadata: HashMap<String, serde_json::Value>,
    pub timestamp: DateTime<Utc>,
}

/// Prediction error (surprise signal) for learning trigger
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct PredictionError {
    pub prediction_id: CognitiveId,
    pub expected: String,
    pub actual: String,
    pub magnitude: f32,
    pub evaluated_at: DateTime<Utc>,
}

/// Re-export ecosystem types for convenience
pub use aurions_contracts::{ModelCapability, ModelDescriptor, ModelEcosystemState, ModelProvider, ModelType};