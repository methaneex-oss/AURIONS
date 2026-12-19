//! Experience acquisition and interpretation with full provenance tracking

use crate::types::*;
use anyhow::Result;
use std::collections::HashMap;
use serde::{Serialize, Deserialize};
use chrono::{DateTime, Utc};

/// Struct tracking the 10 evaluation dimensions for every learning experience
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
    pub timestamp: DateTime<Utc>,
}

/// Native experience acquisition with full provenance tracking
pub fn acquire_experience(
    input: &str,
    modality: Modality,
    provenance_source: String,
) -> Result<(ExperienceEntry, LearningRecord)> {
    let id = Uuid::new_v4();

    let learned_content = input.to_string();
    let evidence: Vec<String> = vec!["native_perception".to_string()];
    let independently_validated = false; // Will be updated when models contribute
    let cross_model_agreement: f32 = 1.0; // Single source: full agreement by default
    let assumptions: Vec<String> = vec!["native_perception".to_string()];
    let applicability_conditions = "Always applicable to text inputs of this modality".to_string();
    let generalizability_score: f32 = 0.7; // Conservative estimate
    let contradicts_existing = false;
    let influence_on_reasoning = "Update confidence and adjust prediction thresholds".to_string();
    let mut metadata = HashMap::new();
    metadata.insert("acquisition_method".to_string(), "native_perception".to_string());

    let learning_record = LearningRecord {
        learned_content,
        source_model: provenance_source,
        evidence,
        independently_validated,
        cross_model_agreement,
        assumptions,
        applicability_conditions,
        generalizability_score,
        contradicts_existing,
        influence_on_reasoning,
        metadata,
        timestamp: Utc::now(),
    };

    let exp = ExperienceEntry {
        id,
        content: input.to_string(),
        modality,
        prediction_error: compute_novelty(input),
        confidence: Confidence::new(0.8),
        provenance: Provenance {
            source: provenance_source,
            timestamp: Utc::now(),
            confidence: Confidence::new(0.8),
            modality,
        },
        timestamp: Utc::now(),
        consolidation_score: 0.0,
        emotional_weight: 0.5,
    };

    Ok((exp, learning_record))
}

/// Compute novelty score based on concept rarity
fn compute_novelty(content: &str) -> f32 {
    if content.is_empty() { return 1.0; }
    let words: std::collections::HashSet<&str> = content.split_whitespace().collect();
    if words.len() <= 1 { return 0.5; }
    // Novelty based on word diversity
    1.0 - (words.len() as f32 / 20.0).min(1.0)
}

/// Extract key concept words from content (filter out stop words)
fn extract_concepts(content: &str) -> Vec<&str> {
    let words: Vec<&str> = content.split_whitespace().collect();
    let stop_words: std::collections::HashSet<&str> = [
        "the", "a", "an", "and", "or", "but", "if", "then", "else", "when", "at", "from",
        "by", "for", "with", "about", "against", "between", "into", "through", "during",
        "before", "after", "above", "below", "to", "from", "up", "down", "in", "out", "on",
        "off", "over", "under", "again", "further", "once", "here", "there", "all", "any",
        "both", "each", "few", "more", "most", "other", "some", "such", "no", "nor", "not",
        "only", "own", "same", "so", "than", "too", "very", "can", "will", "just", "don",
        "should", "now",
    ]
    .into_iter()
    .collect();

    words
        .iter()
        .filter(|w| !stop_words.contains(w.as_ref()) && w.len() > 1)
        .map(|w| *w)
        .collect()
}

/// Compute Jaccard similarity on concept sets
fn concept_similarity(a: &str, b: &str) -> f32 {
    let concepts_a: Vec<&str> = extract_concepts(a);
    let concepts_b: std::collections::HashSet<&str> = extract_concepts(b).into_iter().collect();

    let inter = concepts_a
        .iter()
        .filter(|c| concepts_b.contains(c))
        .count();
    let union = concepts_a.len() + concepts_b.len() - inter;

    if union == 0 { 0.0 } else { inter as f32 / union as f32 }
}

/// Use concept similarity for experience-to-belief comparison
pub fn experience_similarity(exp1: &ExperienceEntry, exp2: &ExperienceEntry) -> f32 {
    concept_similarity(&exp1.content, &exp2.content)
}

/// Check if an experience contradicts existing beliefs in semantic memory
pub fn check_contradiction(exp: &ExperienceEntry, semantic_memory: &SemanticMemory) -> (bool, f32) {
    for belief in semantic_memory.all() {
        let sim = concept_similarity(&exp.content, &belief.proposition);
        if sim > 0.5 && belief.confidence.value() > 0.5 {
            // Found contradiction: similar proposition with high confidence
            return (true, sim);
        }
    }
    (false, 0.0)
}

/// Evaluate whether learned knowledge contradicts existing knowledge
pub fn evaluate_contradiction(learning_record: &LearningRecord, semantic_memory: &SemanticMemory) -> bool {
    for belief in semantic_memory.all() {
        let sim = concept_similarity(&learning_record.learned_content, &belief.proposition);
        if sim > 0.5 && belief.confidence.value() > 0.5 {
            return true;
        }
    }
    false
}

/// Get generalizability-adjusted confidence
pub fn get_adjusted_confidence(base_confidence: Confidence, generalizability: f32) -> f32 {
    base_confidence.value() * generalizability
}