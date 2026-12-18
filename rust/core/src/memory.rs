//! Native memory: episodic, semantic, procedural

use crate::types::*;
use anyhow::Result;

pub struct EpisodicMemory {
    pub capacity: usize,
    pub entries: Vec<ExperienceEntry>,
}

impl EpisodicMemory {
    pub fn new(capacity: usize) -> Self { Self { capacity, entries: Vec::new() } }

    pub fn store(&mut self, entry: ExperienceEntry) {
        self.entries.push(entry);
        if self.entries.len() > self.capacity {
            self.entries.remove(0);
        }
    }

    pub fn retrieve(&self, id: &CognitiveId) -> Option<&ExperienceEntry> {
        self.entries.iter().find(|e| e.id == *id)
    }

    pub fn by_recency(&self, limit: usize) -> Vec<&ExperienceEntry> {
        self.entries.iter().rev().take(limit).collect()
    }

    pub fn by_prediction_error(&self, threshold: f32) -> Vec<&ExperienceEntry> {
        self.entries.iter().filter(|e| e.prediction_error > threshold).collect()
    }

    pub fn consolidate_candidates(&self, threshold: f32) -> Vec<&ExperienceEntry> {
        self.entries.iter().filter(|e| e.consolidation_score >= threshold).collect()
    }
}

pub struct SemanticMemory {
    pub beliefs: Vec<Belief>,
}

impl SemanticMemory {
    pub fn new() -> Self { Self { beliefs: Vec::new() } }

    pub fn store(&mut self, belief: Belief) {
        if let Some(idx) = self.beliefs.iter().position(|b| b.proposition == belief.proposition) {
            self.beliefs[idx] = belief;
        } else {
            self.beliefs.push(belief);
        }
    }

    pub fn query(&self, pattern: &str) -> Vec<&Belief> {
        self.beliefs.iter().filter(|b| b.proposition.contains(pattern)).collect()
    }

    pub fn get(&self, id: &CognitiveId) -> Option<&Belief> {
        self.beliefs.iter().find(|b| b.id == *id)
    }

    pub fn all(&self) -> &[Belief] { &self.beliefs }

    pub fn detect_contradictions(&self) -> Vec<(CognitiveId, CognitiveId, f32)> {
        let mut pairs = Vec::new();
        for (i, a) in self.beliefs.iter().enumerate() {
            for b in self.beliefs.iter().skip(i + 1) {
                let sim = jaccard_similarity(&a.proposition, &b.proposition);
                if sim > 0.5 && (a.confidence.0 - b.confidence.0).abs() > 0.3 {
                    pairs.push((a.id, b.id, sim));
                }
            }
        }
        pairs
    }

    pub fn resolve_contradiction(&mut self, a_id: &CognitiveId, b_id: &CognitiveId) {
        if let Some(a) = self.beliefs.iter_mut().find(|b| b.id == *a_id) {
            a.contradict_evidence.push(*b_id);
            a.confidence = Confidence::new(0.5);
        }
        if let Some(b) = self.beliefs.iter_mut().find(|b| b.id == *b_id) {
            b.contradict_evidence.push(*a_id);
            b.confidence = Confidence::new(0.5);
        }
    }
}

pub struct ProceduralMemory {
    pub skills: Vec<Skill>,
}

impl ProceduralMemory {
    pub fn new() -> Self { Self { skills: Vec::new() } }

    pub fn store(&mut self, skill: Skill) { self.skills.push(skill); }
    pub fn get(&self, id: &CognitiveId) -> Option<&Skill> { self.skills.iter().find(|s| s.id == *id) }
    pub fn record_usage(&mut self, id: &CognitiveId, success: bool) {
        if let Some(s) = self.skills.iter_mut().find(|s| s.id == *id) {
            s.usage_count += 1;
            s.success_rate = (s.success_rate * (s.usage_count - 1) as f32 + if success { 1.0 } else { 0.0 })
                / s.usage_count as f32;
        }
    }
}

fn jaccard_similarity(a: &str, b: &str) -> f32 {
    let set_a: std::collections::HashSet<&str> = a.split_whitespace().collect();
    let set_b: std::collections::HashSet<&str> = b.split_whitespace().collect();
    let intersection = set_a.intersection(&set_b).count();
    let union = set_a.union(&set_b).count();
    if union == 0 { 0.0 } else { intersection as f32 / union as f32 }
}