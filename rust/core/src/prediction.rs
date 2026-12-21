//! Prediction generation and error evaluation for M6 cognitive cycle

use crate::types::*;
use anyhow::Result;
use std::collections::HashMap;
use serde::{Serialize, Deserialize};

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
    ].into_iter().collect();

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

    let inter = concepts_a.iter().filter(|c| concepts_b.contains(c)).count();
    let union = concepts_a.len() + concepts_b.len() - inter;

    if union == 0 { 0.0 } else { inter as f32 / union as f32 }
}

/// Generate a prediction from working memory context — content-aware
pub fn predict(context: &[CognitiveId], criteria: &[String]) -> Result<Prediction> {
    let forecast = if context.is_empty() {
        "No prior context - awaiting experience".to_string()
    } else if context.len() == 1 {
        format!("Predict based on 1 cognitive context: {}", criteria.join(", "))
    } else {
        let concepts: Vec<&str> = criteria.iter().flat_map(|c| c.split_whitespace()).collect();
        format!("Predict based on {} cognitive contexts, concepts: {}", context.len(), concepts.join(", "))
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

#[cfg(test)]
mod tests {
    use super::*;
    use crate::types::*;

    #[test]
    fn test_prediction_empty_context() {
        let pred = predict(&[], &["general"].to_string()).unwrap();
        assert!(pred.forecast.contains("awaiting experience"));
    }

    #[test]
    fn test_prediction_with_context() {
        let context = vec![Uuid::new_v4()];
        let pred = predict(&context, &["reasoning"].to_string()).unwrap();
        assert!(!pred.forecast.is_empty());
        assert!(pred.confidence.value() > 0.0);
    }

    #[test]
    fn test_prediction_error_evaluation() {
        let pred_id = Uuid::new_v4();
        let pe = evaluate(&pred_id, "tokens are text pieces", "tokens are not text pieces").unwrap();
        assert!(pe.magnitude > 0.5); // Should be different
    }

    #[test]
    fn test_concept_similarity() {
        let sim = concept_similarity("tokens are text pieces", "text pieces that AI models process");
        assert!(sim > 0.0);
        assert!(sim <= 1.0);

        let sim2 = concept_similarity("tokens are text pieces", "bananas are yellow fruits");
        assert!(sim2 < sim);
    }
}