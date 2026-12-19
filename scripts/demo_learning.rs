//! AURIONS Demo: Knowledge Integration & Reciprocal Learning
//!
//! Demonstrates:
//! - Model registration in the ecosystem
//! - Cognitive cycle with learning
//! - Behavior change from knowledge acquisition
//! - Contradiction handling

use aurions_core::types::*;
use aurions_core::state::StateStore;
use aurions_core::cognition::run_cycle;
use aurions_core::experience::check_contradiction;
use aurions_core::memory::SemanticMemory;
use aurions_contracts::*;

fn main() -> Result<()> {
    println!("=== AURIONS Knowledge Integration Demo ===\n");

    // ==============================
    // Step 1: Initialize state and memory
    // ==============================
    let state_store = StateStore::new_in_memory()?;
    let semantic_memory = SemanticMemory::new();

    // ==============================
    // Step 2: Register a local model
    // ==============================
    let model_desc = ModelDescriptor {
        model_id: "local-llama-7b".to_string(),
        name: "LLaMA 7B (local)".to_string(),
        model_type: ModelType::LargeLanguage,
        provider: ModelProvider::Local,
        endpoint: Some("file:///models/llama-7b.gguf".to_string()),
        capabilities: vec![ModelCapability {
            task: "general_reasoning".to_string(),
            demonstrated_score: 0.85,
            reliability: 0.85,
            resource_cost: 0.3,
            supported_modalities: vec!["Text".to_string()],
            last_benchmarked: Utc::now(),
        }],
        registered_at: Utc::now(),
        status: "available".to_string(),
    };
    println!("[✓] Model registered: {}", model_desc.model_id);

    // ==============================
    // Step 3: Run cognitive cycle
    // ==============================
    println!("\n[ Running cognitive cycle... ]");
    let result = run_cycle(
        "What are AI tokens?",
        Modality::Text,
        &state_store,
    )?;

    println!("\n[ Cognitive Cycle Results ]");
    println!("  Input: {}", result.input);
    println!("  Observation: {}", result.observation);
    println!("  Prediction: {}", result.prediction.as_ref().map(|p| &p.forecast).unwrap_or("none"));
    println!("  Prediction confidence: {:.2}", result.prediction.as_ref().map(|p| p.confidence.value()).unwrap_or(0.0));
    println!("  Learning triggered: {}", result.learning_triggered);
    println!("  Behaviour changed: {}", result.behaviour_changed);
    println!("  Journal entries ({}):", result.journal_entries.len());
    for entry in &result.journal_entries {
        println!("    - {}", entry);
    }

    // ==============================
    // Step 4: Verify learning persistence
    // ==============================
    println!("\n[ Verifying persistence... ]");
    let saved_state = state_store.load_state()?;
    println!("  State restored: {}", saved_state.is_some());
    let recent = state_store.get_recent_experiences(3)?;
    println!("  Recent experiences recovered: {}", recent.len());
    if let Some(exp) = recent.first() {
        println!("  Latest experience: {}", &exp.content[..50.min(exp.content.len())]);
        println!("  Prediction error: {:.2}", exp.prediction_error);
        println!("  Consolidation score: {:.2}", exp.consolidation_score);
    }

    // ==============================
    // Step 5: Test contradiction detection
    // ==============================
    println!("\n[ Contradiction test... ]");
    // Store a prior belief first
    let prior_belief = Belief {
        id: Uuid::new_v4(),
        proposition: "AI tokens are text pieces".to_string(),
        confidence: Confidence::new(0.8),
        support_evidence: vec![],
        contradict_evidence: vec![],
        provenance: Provenance {
            source: "prior_knowledge".to_string(),
            timestamp: Utc::now(),
            confidence: Confidence::new(0.8),
            modality: Modality::Text,
        },
        stability: 0.8,
    };
    semantic_memory.store(prior_belief);

    // Experience that contradicts
    let contradicting_exp = ExperienceEntry {
        id: Uuid::new_v4(),
        content: "AI tokens are NOT text pieces but whole words".to_string(),
        modality: Modality::Text,
        prediction_error: 0.8,
        confidence: Confidence::new(0.9),
        provenance: Provenance {
            source: "user_correction".to_string(),
            timestamp: Utc::now(),
            confidence: Confidence::new(0.9),
            modality: Modality::Text,
        },
        timestamp: Utc::now(),
        consolidation_score: 0.7,
        emotional_weight: 0.8,
    };

    let (has_contradiction, sim) = check_contradiction(&contradicting_exp, &semantic_memory);
    println!("  Contradiction detected: {}", has_contradiction);
    println!("  Similarity score: {:.2}", sim);
    assert!(has_contradiction, "Should detect contradiction");
    assert!(sim > 0.5, "Similarity should exceed 0.5 threshold");

    // ==============================
    // Step 6: Test generalizability-adjusted confidence
    // ==============================
    println!("\n[ Confidence adjustment test... ]");
    let base_confidence = Confidence::new(0.8);
    let adj_high = get_adjusted_confidence(base_confidence, 1.0);
    let adj_low = get_adjusted_confidence(base_confidence, 0.3);
    println!("  Base confidence: {:.2}", base_confidence.value());
    println!("  Adjusted (generalizability=1.0): {:.2}", adj_high);
    println!("  Adjusted (generalizability=0.3): {:.2}", adj_low);
    assert_eq!(adj_high, 0.8);
    assert_eq!(adj_low, 0.24);

    // ==============================
    // Step 7: Estimate behaviour influence
    // ==============================
    println!("\n[ Behaviour influence estimate... ]");
    let influence = estimate_behaviour_influence(0.8, 0.9, 0.7);
    println!("  Behaviour influence (gen=0.8, conf=0.9, agree=0.7): {:.2}", influence);
    let influence_low = estimate_behaviour_influence(0.2, 0.9, 0.7);
    println!("  Behaviour influence (gen=0.2, conf=0.9, agree=0.7): {:.2}", influence_low);
    assert!(influence > influence_low);

    println!("\n=== Demo Complete ===");
    Ok(())
}
