//! Prediction generation and error evaluation

use crate::types::*;
use anyhow::Result;

pub fn predict(context: &[CognitiveId], _criteria: &[String]) -> Result<Prediction> {
    let forecast = if context.is_empty() {
        "No prior context - awaiting experience".to_string()
    } else if context.len() == 1 {
        format!("Predict based on 1 cognitive context")
    } else {
        format!("Predict based on {} cognitive contexts", context.len())
    };
    Ok(Prediction {
        id: Uuid::new_v4(),
        forecast,
        confidence: Confidence::new(0.7),
        horizon_seconds: 60,
    })
}

pub fn evaluate(
    prediction_id: &CognitiveId,
    expected: &str,
    actual: &str,
) -> Result<PredictionError> {
    let magnitude = if actual.is_empty() { 0.0 } else { 1.0 - similarity(expected, actual) };
    Ok(PredictionError {
        prediction_id: *prediction_id,
        expected: expected.to_string(),
        actual: actual.to_string(),
        magnitude,
        evaluated_at: Utc::now(),
    })
}

fn similarity(a: &str, b: &str) -> f32 {
    let set_a: std::collections::HashSet<&str> = a.split_whitespace().collect();
    let set_b: std::collections::HashSet<&str> = b.split_whitespace().collect();
    if set_a.is_empty() || set_b.is_empty() { return 0.0; }
    let inter = set_a.intersection(&set_b).count();
    let union = set_a.union(&set_b).count();
    inter as f32 / union as f32
}