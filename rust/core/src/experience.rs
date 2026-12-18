//! Experience acquisition and prediction-error evaluation

use crate::types::*;
use anyhow::Result;

pub fn acquire_experience(
    input: &str,
    modality: Modality,
    provenance_source: String,
) -> Result<ExperienceEntry> {
    let id = Uuid::new_v4();

    Ok(ExperienceEntry {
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
    })
}

pub fn evaluate_prediction(
    prediction: &Prediction,
    actual: &str,
) -> (f32, String) {
    let magnitude = if actual.is_empty() {
        0.0
    } else {
        1.0 - similarity(&prediction.forecast, actual)
    };
    (magnitude, actual.to_string())
}

fn compute_novelty(content: &str) -> f32 {
    if content.is_empty() { return 1.0; }
    let words: std::collections::HashSet<&str> = content.split_whitespace().collect();
    if words.len() <= 1 { return 0.5; }
    1.0 - (words.len() as f32 / 20.0).min(1.0)
}

fn similarity(a: &str, b: &str) -> f32 {
    let set_a: std::collections::HashSet<&str> = a.split_whitespace().collect();
    let set_b: std::collections::HashSet<&str> = b.split_whitespace().collect();
    if set_a.is_empty() || set_b.is_empty() { return 0.0; }
    let inter = set_a.intersection(&set_b).count();
    let union = set_a.union(&set_b).count();
    inter as f32 / union as f32
}