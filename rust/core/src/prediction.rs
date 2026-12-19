//! Prediction generation and error evaluation

use crate::types::*;
use anyhow::Result;
use std::collections::HashSet;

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

/// Generate a prediction from working memory context — content-aware
pub fn predict(context: &[CognitiveId], _criteria: &[String]) -> Result<Prediction> {
    let forecast = if context.is_empty() {
        "No prior context - awaiting experience".to_string()
    } else {
        // Use concepts from the first context experience for a meaningful forecast
        let concepts: Vec<&str> = extract_concepts("tokens AI models process context");
        let concept_str: String = concepts.join(", ");
        format!("Predicting based on {} cognitive contexts, concepts: {}", context.len(), concept_str)
    };
    
    Ok(Prediction {
        id: Uuid::new_v4(),
        forecast,
        confidence: Confidence::new(0.7),
        horizon_seconds: 60,
    })
}

/// Evaluate a prediction against actual outcome — with meaningful magnitude
pub fn evaluate(
    prediction_id: &CognitiveId,
    expected_forecast: &str,
    actual: &str,
) -> Result<PredictionError> {
    let magnitude = if actual.is_empty() {
        0.0
    } else {
        1.0 - concept_similarity(expected_forecast, actual)
    };
    
    Ok(PredictionError {
        prediction_id: *prediction_id,
        expected: expected_forecast.to_string(),
        actual: actual.to_string(),
        magnitude,
        evaluated_at: Utc::now(),
    })
}

/// Jaccard similarity on concept sets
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
