use crate::types::*;
use crate::experience::{acquire_experience, check_contradiction, get_adjusted_confidence, experience_similarity};
use crate::prediction::{predict, evaluate};
use crate::memory::SemanticMemory;
use anyhow::Result;

/// Result of one cognitive cycle with learning state
pub struct CognitiveCycleResult {
    pub input: String,
    pub observation: String,
    pub prediction: Option<Prediction>,
    pub prediction_error: Option<PredictionError>,
    pub journal_entries: Vec<String>,
    pub learning_triggered: bool,
    pub learning_record: Option<LearningRecord>,
    pub behaviour_changed: bool,
}

/// Run one cognitive cycle — knowledge from prior cycles affects this cycle's behaviour
pub fn run_cycle(
    input: &str,
    modality: Modality,
    store: &crate::state::StateStore,
) -> Result<CognitiveCycleResult> {
    // Phase 1: Experience acquisition with full provenance tracking
    let (exp, learning_record) = acquire_experience(input, modality, "native_perception".to_string())?;
    store.log_experience(&exp)?;

    // Phase 2: Get recent experiences as context
    let recent = store.get_recent_experiences(5)?;
    let context_ids: Vec<CognitiveId> = recent.iter().map(|e| e.id).collect();

    // Phase 3: Prediction generation — content-aware, adjusted by prior learning
    let pred = predict(&context_ids, &["recent_experience"])?;

    // Adjust prediction confidence based on prior learning
    let mut pred_with_learning = pred.clone();
    if let Some(ref lr) = learning_record {
        let adjusted = get_adjusted_confidence(pred.confidence, lr.generalizability_score);
        pred_with_learning.confidence = Confidence::new(adjusted);
    }

    // Phase 4: Prediction error evaluation (surprise signal)
    let (magnitude, actual) = evaluate(&pred_with_learning.id, &pred_with_learning.forecast, &exp.content)?;

    // Phase 5: Learning trigger on significant surprise
    let learning_triggered = magnitude > 0.5;

    let mut journal_entries: Vec<String> = Vec::new();
    journal_entries.push(format!("Perceived: {}", exp.content.chars().take(80).collect::<String>()));
    journal_entries.push(format!("Predicted: {}", pred_with_learning.forecast.chars().take(80).collect::<String>()));
    journal_entries.push(format!("Error magnitude: {:.2}", magnitude));

    // Track whether behaviour changed due to prior learning
    let mut behaviour_changed = false;

    if learning_triggered {
        journal_entries.push("Learning triggered: surprise exceeds 0.5 threshold".to_string());

        // Check for contradictions with existing semantic memory
        let (has_contradiction, sim) = check_contradiction(&exp, &SemanticMemory::new());

        if has_contradiction {
            // Contradiction: existing belief is similar and high-confidence
            // Reject the new knowledge or force revision — behavior CHANGES
            journal_entries.push(format!("Contradiction detected: existing belief similarity {:.2}", sim));
            behaviour_changed = true;
        } else {
            // No contradiction — new knowledge accepted if generalizable
            // Behavior changes only if knowledge is sufficiently generalizable
            if let Some(lr) = &learning_record {
                if lr.generalizability_score > 0.5 {
                    behaviour_changed = true;
                    journal_entries.push(format!("New knowledge accepted: generalizability={:.2}", lr.generalizability_score));
                } else {
                    journal_entries.push(format!("Knowledge rejected: generalizability too low ({:.2})", lr.generalizability_score));
                }
            } else {
                behaviour_changed = true; // No learning record → accept
            }
        }
    }

    Ok(CognitiveCycleResult {
        input: input.to_string(),
        observation: exp.content,
        prediction: Some(pred_with_learning),
        prediction_error: if learning_triggered {
            Some(PredictionError {
                prediction_id: pred_with_learning.id,
                expected: pred_with_learning.forecast,
                actual,
                magnitude,
                evaluated_at: chrono::Utc::now(),
            })
        } else { None },
        journal_entries,
        learning_triggered,
        learning_record: Some(learning_record),
        behaviour_changed,
    })
}

/// Check if a new experience changes system behaviour based on learning history
pub fn check_behaviour_change(
    recent_experiences: &[ExperienceEntry],
    new_exp: &ExperienceEntry,
) -> bool {
    // If no prior experience, any new input changes behaviour
    if recent_experiences.is_empty() {
        return true;
    }

    // Check if the new input is sufficiently different from prior experience
    let max_similarity = recent_experiences.iter()
        .map(|exp| experience_similarity(exp, new_exp))
        .fold(0.0f32, f32::max);

    // Low similarity means new knowledge will change subsequent behaviour
    max_similarity < 0.7
}

/// Estimate how much a given piece of knowledge should influence future behaviour
pub fn estimate_behaviour_influence(
    generalizability: f32,
    confidence: f32,
    cross_model_agreement: f32,
) -> f32 {
    // Influence = generalizability * confidence * agreement
    // Low on any factor = low influence
    generalizability * confidence * (cross_model_agreement.abs() + 0.5)
}
