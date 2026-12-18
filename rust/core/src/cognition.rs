//! Cognitive cycle orchestrator — the core "brain" loop

use crate::types::*;
use crate::experience::acquire_experience;
use crate::prediction::{predict, evaluate};
use anyhow::Result;

pub fn run_cycle(
    input: &str,
    modality: Modality,
    store: &crate::state::StateStore,
) -> Result<CognitiveCycleResult> {
    // Phase 1: Experience acquisition
    let exp = acquire_experience(input, modality, "native_perception".to_string())?;
    store.log_experience(&exp)?;

    // Phase 2: Working memory context
    let recent = store.get_recent_experiences(5)?;
    let context_ids: Vec<CognitiveId> = recent.iter().map(|e| e.id).collect();

    // Phase 3: Prediction generation
    let pred = predict(&context_ids, &["recent_experience"])?;

    // Phase 4: Prediction error evaluation (surprise signal)
    let (magnitude, actual) = evaluate(&pred.id, &pred.forecast, &exp.content)?;

    // Phase 5: Learning trigger on significant surprise
    let learning_triggered = magnitude > 0.5;

    let mut journal_entries: Vec<String> = Vec::new();
    journal_entries.push(format!("Perceived: {}", exp.content.chars().take(80).collect::<String>()));
    journal_entries.push(format!("Predicted: {}", pred.forecast.chars().take(80).collect::<String>()));
    journal_entries.push(format!("Error magnitude: {:.2}", magnitude));
    if learning_triggered {
        journal_entries.push("Learning triggered: surprise exceeds 0.5 threshold".to_string());
    }

    Ok(CognitiveCycleResult {
        input: input.to_string(),
        observation: exp.content,
        prediction: Some(pred),
        prediction_error: if learning_triggered { Some(actual) } else { None },
        journal_entries,
        learning_triggered,
    })
}

pub struct CognitiveCycleResult {
    pub input: String,
    pub observation: String,
    pub prediction: Option<Prediction>,
    pub prediction_error: Option<String>,
    pub journal_entries: Vec<String>,
    pub learning_triggered: bool,
}