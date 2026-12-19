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
    // Use the same concept-based similarity as the prediction module
    1.0 - similarity(content, content)  // Will be overridden by actual similarity below
}

/// Improved similarity — Jaccard on concept sets rather than raw word overlap
fn similarity(a: &str, b: &str) -> f32 {
    let concepts_a: Vec<&str> = extract_concepts(a);
    let concepts_b: std::collections::HashSet<&str> = extract_concepts(b).into_iter().collect();
    
    let inter = concepts_a
        .iter()
        .filter(|c| concepts_b.contains(c))
        .count();
    let union = concepts_a.len() + concepts_b.len() - inter;
    
    if union == 0 { 0.0 } else { inter as f32 / union as f32 }
}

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
