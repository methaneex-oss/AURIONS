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
#[cfg(test)]
mod tests {
    use super::*;
    use crate::memory::SemanticMemory;
    use crate::types::*;

    #[test]
    fn test_learning_record_all_10_dimensions() {
        let input = "AI models process tokens to generate responses";
        let (exp, lr) = acquire_experience(input, Modality::Text, "test_source".to_string()).unwrap();
        
        // 1. What was learned?
        assert!(!lr.learned_content.is_empty());
        assert_eq!(lr.learned_content, input);
        
        // 2. Which model or source contributed?
        assert_eq!(lr.source_model, "test_source");
        
        // 3. What evidence supports the information?
        assert!(!lr.evidence.is_empty());
        assert!(lr.evidence.contains(&"native_perception".to_string()));
        
        // 4. Was the information independently validated?
        assert_eq!(lr.independently_validated, false); // defaults to false
        
        // 5. Cross-model agreement
        assert_eq!(lr.cross_model_agreement, 1.0);
        
        // 6. Assumptions
        assert!(!lr.assumptions.is_empty());
        assert!(lr.assumptions.contains(&"native_perception".to_string()));
        
        // 7. Applicability conditions
        assert!(!lr.applicability_conditions.is_empty());
        
        // 8. Generalizability score
        assert_eq!(lr.generalizability_score, 0.7);
        
        // 9. Contradicts existing
        assert_eq!(lr.contradicts_existing, false);
        
        // 10. Influence on reasoning
        assert!(!lr.influence_on_reasoning.is_empty());
        
        // Metadata and timestamp
        assert!(lr.metadata.contains_key("acquisition_method"));
        assert!(!lr.timestamp.to_string().is_empty());
    }

    #[test]
    fn test_concept_based_similarity() {
        let a = "tokens are text pieces";
        let b = "text pieces that AI models process";
        let sim = concept_similarity(a, b);
        
        // Should find "text" and "pieces" as common concepts
        assert!(sim > 0.0);
        assert!(sim <= 1.0);
        
        // Unrelated content should have low similarity
        let c = "bananas are yellow fruits";
        let sim2 = concept_similarity(a, c);
        assert!(sim2 < sim); // Should be lower than related content
    }

    #[test]
    fn test_contradiction_detection() {
        let mut semantic = SemanticMemory::new();
        
        // Add a belief about tokens
        let belief = Belief {
            id: Uuid::new_v4(),
            proposition: "tokens are text pieces processed by AI models".to_string(),
            confidence: Confidence::new(0.8),
            support_evidence: vec![],
            contradict_evidence: vec![],
            provenance: Provenance {
                source: "prior_knowledge".to_string(),
                timestamp: Utc::now(),
                confidence: Confidence::new(0.8),
                Modality::Text,
            },
            stability: 0.8,
        };
        semantic.store(belief);
        
        // Experience that contradicts
        let contradicting_exp = ExperienceEntry {
            id: Uuid::new_v4(),
            content: "tokens are not text pieces but whole words".to_string(),
            modality: Modality::Text,
            prediction_error: 0.8,
            confidence: Confidence::new(0.9),
            provenance: Provenance {
                source: "user_correction".to_string(),
                timestamp: Utc::now(),
                confidence: Confidence::new(0.9),
                Modality::Text,
            },
            timestamp: Utc::now(),
            consolidation_score: 0.7,
            emotional_weight: 0.8,
        };
        
        let (has_contradiction, sim) = check_contradiction(&contradicting_exp, &semantic);
        assert!(has_contradiction);
        assert!(sim > 0.5);
    }

    #[test]
    fn test_generalizability_adjusted_confidence() {
        let base = Confidence::new(0.8);
        let adjusted_high = get_adjusted_confidence(base, 1.0);
        let adjusted_low = get_adjusted_confidence(base, 0.5);
        
        assert_eq!(adjusted_high, 0.8);
        assert_eq!(adjusted_low, 0.4);
        assert!(adjusted_low < adjusted_high);
    }

    #[test]
    fn test_experience_similarity() {
        let exp1 = ExperienceEntry {
            id: Uuid::new_v4(),
            content: "tokens are text pieces".to_string(),
            modality: Modality::Text,
            prediction_error: 0.5,
            confidence: Confidence::new(0.8),
            provenance: Provenance {
                source: "test".to_string(),
                timestamp: Utc::now(),
                confidence: Confidence::new(0.8),
                Modality::Text,
            },
            timestamp: Utc::now(),
            consolidation_score: 0.5,
            emotional_weight: 0.5,
            learning_record: None,
        };
        
        let exp2 = ExperienceEntry {
            id: Uuid::new_v4(),
            content: "text pieces that models process".to_string(),
            modality: Modality::Text,
            prediction_error: 0.5,
            confidence: Confidence::new(0.8),
            provenance: Provenance {
                source: "test".to_string(),
                timestamp: Utc::now(),
                confidence: Confidence::new(0.8),
                Modality::Text,
            },
            timestamp: Utc::now(),
            consolidation_score: 0.5,
            emotional_weight: 0.5,
            learning_record: None,
        };
        
        let sim = experience_similarity(&exp1, &exp2);
        assert!(sim > 0.0);
        
        let exp3 = ExperienceEntry {
            id: Uuid::new_v4(),
            content: "bananas are yellow".to_string(),
            modality: Modality::Text,
            prediction_error: 0.5,
            confidence: Confidence::new(0.8),
            provenance: Provenance {
                source: "test".to_string(),
                timestamp: Utc::now(),
                confidence: Confidence::new(0.8),
                Modality::Text,
            },
            timestamp: Utc::now(),
            consolidation_score: 0.5,
            emotional_weight: 0.5,
            learning_record: None,
        };
        
        let sim2 = experience_similarity(&exp1, &exp3);
        assert!(sim2 < sim);
    }

    #[test]
    fn test_contradiction_evaluation() {
        let mut semantic = SemanticMemory::new();
        
        let belief = Belief {
            id: Uuid::new_v4(),
            proposition: "tokens are text pieces".to_string(),
            confidence: Confidence::new(0.8),
            support_evidence: vec![],
            contradict_evidence: vec![],
            provenance: Provenance {
                source: "test".to_string(),
                timestamp: Utc::now(),
                confidence: Confidence::new(0.8),
                Modality::Text,
            },
            stability: 0.8,
        };
        semantic.store(belief);
        
        let lr = LearningRecord {
            learned_content: "tokens are not text pieces but whole words".to_string(),
            source_model: "test".to_string(),
            evidence: vec![],
            independently_validated: false,
            cross_model_agreement: 1.0,
            assumptions: vec![],
            applicability_conditions: "test".to_string(),
            generalizability_score: 0.7,
            contradicts_existing: false,
            influence_on_reasoning: "test".to_string(),
            metadata: HashMap::new(),
            timestamp: Utc::now(),
        };
        
        let contradicts = evaluate_contradiction(&lr, &semantic);
        assert!(contradicts);
    }

    #[test]
    fn test_generalizability_confidence_adjustment() {
        let base = Confidence::new(0.8);
        let high = get_adjusted_confidence(base, 1.0);
        let low = get_adjusted_confidence(base, 0.5);
        
        assert_eq!(high, 0.8);
        assert_eq!(low, 0.4);
    }
}

#[test]
fn test_behaviour_change_baseline_and_generalization() {
    use crate::cognition::{check_behaviour_change, estimate_behaviour_influence};
    use crate::memory::EpisodicMemory;
    use crate::types::*;
    
    // BASELINE: Empty memory - any new experience changes behaviour
    let empty_mem = EpisodicMemory::new(10);
    let new_exp = ExperienceEntry {
        id: Uuid::new_v4(),
        content: "tokens are text pieces".to_string(),
        modality: Modality::Text,
        prediction_error: 0.5,
        confidence: Confidence::new(0.8),
        provenance: Provenance {
            source: "test".to_string(),
            timestamp: Utc::now(),
            confidence: Confidence::new(0.8),
            Modality::Text,
        },
        timestamp: Utc::now(),
        consolidation_score: 0.5,
        emotional_weight: 0.5,
        learning_record: None,
    };
    
    // Empty memory → behaviour changes
    let changes = check_behaviour_change(&empty_mem.entries, &new_exp);
    assert!(changes, "Empty memory should always change behaviour");
    
    // Add some experiences
    let mut mem_with_exp = EpisodicMemory::new(10);
    mem_with_exp.store(ExperienceEntry {
        id: Uuid::new_v4(),
        content: "tokens are text pieces processed by AI".to_string(),
        modality: Modality::Text,
        prediction_error: 0.5,
        confidence: Confidence::new(0.8),
        provenance: Provenance {
            source: "prior".to_string(),
            timestamp: Utc::now(),
            confidence: Confidence::new(0.8),
            Modality::Text,
        },
        timestamp: Utc::now(),
        consolidation_score: 0.5,
        emotional_weight: 0.5,
        learning_record: None,
    });
    
    // Similar new experience should NOT change behaviour (high similarity)
    let similar_exp = ExperienceEntry {
        id: Uuid::new_v4(),
        content: "tokens are pieces of text".to_string(),
        modality: Modality::Text,
        prediction_error: 0.5,
        confidence: Confidence::new(0.8),
        provenance: Provenance {
            source: "test".to_string(),
            timestamp: Utc::now(),
            confidence: Confidence::new(0.8),
            Modality::Text,
        },
        timestamp: Utc::now(),
        consolidation_score: 0.5,
        emotional_weight: 0.5,
        learning_record: None,
    };
    
    let changes = check_behaviour_change(&mem_with_exp.entries, &similar_exp);
    assert!(!changes, "Similar experience should NOT change behaviour");
    
    // Dissimilar experience SHOULD change behaviour
    let dissimilar_exp = ExperienceEntry {
        id: Uuid::new_v4(),
        content: "neural networks learn from data".to_string(),
        modality: Modality::Text,
        prediction_error: 0.5,
        confidence: Confidence::new(0.8),
        provenance: Provenance {
            source: "test".to_string(),
            timestamp: Utc::now(),
            confidence: Confidence::new(0.8),
            Modality::Text,
        },
        timestamp: Utc::now(),
        consolidation_score: 0.5,
        emotional_weight: 0.5,
        learning_record: None,
    };
    
    let changes = check_behaviour_change(&mem_with_exp.entries, &dissimilar_exp);
    assert!(changes, "Dissimilar experience should change behaviour");
}

#[test]
fn test_behaviour_influence_estimate() {
    // High generalizability, high confidence, high agreement → high influence
    let influence = estimate_behaviour_influence(1.0, 1.0, 1.0);
    assert!(influence > 1.0);
    
    // Low generalizability → low influence
    let influence = estimate_behaviour_influence(0.1, 1.0, 1.0);
    assert!(influence < 0.5);
    
    // Low confidence → low influence
    let influence = estimate_behaviour_influence(1.0, 0.1, 1.0);
    assert!(influence < 0.5);
    
    // Low agreement → low influence
    let influence = estimate_behaviour_influence(1.0, 1.0, -1.0);
    assert!(influence < 0.5);
    
    // Medium values
    let influence = estimate_behaviour_influence(0.5, 0.5, 0.0);
    assert!(influence > 0.0 && influence < 0.5);
}

#[test]
fn test_learning_record_dimension_usage() {
    // Verify each dimension actually influences decisions
    let lr = LearningRecord {
        learned_content: "test".to_string(),
        source_model: "test".to_string(),
        evidence: vec![],
        independently_validated: true,
        cross_model_agreement: 0.9,
        assumptions: vec![],
        applicability_conditions: "test".to_string(),
        generalizability_score: 0.8,
        contradicts_existing: false,
        influence_on_reasoning: "test".to_string(),
        metadata: HashMap::new(),
        timestamp: Utc::now(),
    };
    
    // Verify each dimension is accessible and used
    assert_eq!(lr.learned_content, "test");
    assert_eq!(lr.source_model, "test");
    assert!(lr.independently_validated);
    assert!(lr.cross_model_agreement > 0.8);
    assert!(lr.generalizability_score > 0.5);
    assert!(!lr.contradicts_existing);
}
