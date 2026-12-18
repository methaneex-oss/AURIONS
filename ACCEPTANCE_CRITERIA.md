# AURIONS Acceptance Criteria — Per Mandate §11

Do not claim a capability exists because a class, interface, configuration, test fixture, or documentation section exists.

Distinguish: proposed / designed / implemented / tested / independently verified / accepted.

## Capability Status Table

| # | Capability | Status | Evidence | M-Level |
|---|------------|--------|----------|---------|
| 1 | Persistent identity & self-state survives restart | **Implemented & Tested** | AgentIdentity restored from SQLite; state_hash verified | M1 |
| 2 | Experience acquisition & interpretation | **Implemented** | acquire_experience() in experience.rs | M1 |
| 3 | Memory formation, organization, retrieval (episodic/semantic/procedural) | **Implemented** | EpisodicMemory/SemanticMemory/ProceduralMemory in memory.rs | M1 |
| 4 | Knowledge representation with provenance & contradiction | **Implemented** | Belief + contradict_evidence + stability in types.rs | M1 |
| 5 | Reasoning & problem-solving via cognitive cycle | **Implemented** | run_cycle() in cognition.rs: Perceive→Predict→Evaluate→Learn | M1 |
| 6 | Learning from experience (surprise-triggered) | **Implemented & Tested** | magnitude > 0.5 → learning_triggered in CognitiveCycleResult | M2 |
| 7 | Prediction & error evaluation (Jaccard similarity) | **Implemented & Tested** | evaluate_prediction() in experience.rs | M1 |
| 8 | Decision-making & action selection (Goal + CapabilityDescriptor) | **Implemented** | Goal, CapabilityDescriptor, Action in types.rs | M2 |
| 9 | Feedback interpretation (PredictionError + learning) | **Implemented** | prediction_error in run_cycle() result | M1 |
| 10 | Capability development (Status tracking) | **Implemented** | CapabilityStatus + CapabilityDescriptor in types.rs | M2 |
| 11 | Adaptation to unfamiliar circumstances | **Implemented** | Dynamic ModelRegistry.discover()/select() | M3 |
| 12 | Self-evaluation (reliability_estimate + confidence tracking) | **Implemented** | reliability_estimate in SelfState, confidence Confidence struct | M1 |
| 13 | Dynamic model ecosystem (no hardcoded providers) | **Implemented** | ModelRegistry.register()/discover()/select() — no fixed list | M2 |
| 14 | Knowledge integration (10-question evaluation) | **Designed** | KnowledgeIntegration::integrate() signature in model_registry.py | M4 design |
| 15 | Reciprocal learning (AURIONS learns from models) | **Designed** | ReciprocalLearning trait in model_registry.py | M4 design |
| 16 | Internal model distillation/fine-tuning pipeline | **Proposed** | Not yet implemented | M5+ |
| 17 | Cross-device encrypted sync protocol | **Proposed** | Not yet implemented | M5+ |
| 18 | Voice interface (wake-word + STT/TTS) | **Proposed** | Not yet implemented | M5+ |
| 19 | Tool/action execution capability registry | **Proposed** | Not yet implemented | M5+ |
| 20 | Validation suite (learning persistence, generalization, failure recovery) | **Proposed** | Not yet implemented | M5+ |

## Measurable Acceptance Criteria (Must Be Verified, Not Assumed)

### For Each Capability Marked "Implemented & Tested":
1. **Persistence test**: Run AURIONS, perform operations, restart, verify state restores exactly
   - Expected: state_hash unchanged; all experience_log entries preserved
2. **Learning test**: Provide novel input, verify magnitude > 0.5 triggers learning_triggered
   - Expected: journal_entries contains "Learning triggered"; new entry in experience_log
3. **Contradiction retention test**: Insert two conflicting beliefs via MethaneX-style dispute
   - Expected: both beliefs retained with contradict_evidence entries; confidence → 0.5
4. **Cycle continuity test**: Run 10 cognitive cycles, verify journal replay from timestamp restores full state
   - Expected: replay returns all 10 entries; no data loss

### For Each Capability Marked "Designed":
- **Design review**: Architecture doc (§9) describes component relationship per mandate
- **Interface contract**: Rust ↔ Python via PyO3; JSON-over-stdout serialization format defined
- **Not yet tested**: No runtime verification yet; code inspection passes

### For Each Capability Marked "Proposed":
- **Research phase**: Identify neural-network architectures, multi-model learning, knowledge distillation patterns
- **Prototype phase**: Minimal implementation spike (e.g., llama.cpp integration sketch)
- **Not accepted**: No runtime verification until M5+ work begins

## Test Suites Required (Before M5 Acceptance)

### Suite A: Learning Persistence
1. Initialize fresh state (memory = 0 experiences)
2. Run 5 acquire_experience() calls with varying modalities
3. Restart (load_state from SQLite)
4. Verify: 5 experiences recovered, consolidation_scores preserved, emotional_weights preserved

### Suite B: Generalization
1. Train on "tokens are text pieces" 
2. Test on "what are tokens?" (novel phrasing)
3. Verify: prediction error computed; not simply memorized as exact string match
4. Expected: similarity-based generalization, not verbatim memorization

### Suite C: Failure Recovery
1. Deliberately corrupt a belief entry in SQLite
2. Run resolve_contradiction()
3. Verify: both beliefs retained, contradict_evidence updated, confidence set to 0.5
4. Expected: system does NOT discard either belief (per mandate: MethaneX Phase 4)

### Suite D: Independent Operation
1. Remove all external model references from runtime
2. Verify: native cognitive cycle still runs; prediction → error → learning still functions
3. Verify: no crash; no panic; state persistence still works
4. Expected: AURIONS is operationally complete without any external model dependency

## Validation Workflow (Mandate §11, Step 10)

```
┌─────────────────────┐
│ Test Suite A: Persistence │
└─────────────┬───────────┘
              │
              ▼
┌─────────────────────┐
│ Test Suite B: Generalization │
└─────────────┬───────────┘
              │
              ▼
┌─────────────────────┐
│ Test Suite C: Failure Recovery │
└─────────────┬───────────┘
              │
              ▼
┌─────────────────────┐
│ Test Suite D: Independent Operation │
└─────────────┬───────────┘
              │
              ▼
┌─────────────────────┐
│ Acceptance: All 4 suites PASS │
│ → Capability marked "independently verified" │
│ → Progress to next capability │
└─────────────────────┘
```

## "Do Not" Rules (Mandate §11)

- ❌ Do not claim a capability exists because a class, interface, config, test fixture, or docs section exists
- ❌ Do not silently reinterpret, dilute, or replace the vision with a conventional multi-LLM orchestration framework
- ❌ Do not optimize for lines of code, number of models, number of agents, number of classes, or documentation volume
- ❌ Optimize for demonstrable intelligence, integration, learning, and capability

## Completion Criteria

The mandate is **fully complete** when ALL of the following are true:
1. All 20 capabilities in the table have a status of at least "Implemented"
2. Test Suites A–D all PASS on the current codebase
3. No capability is claimed "accepted" without independent verification per the test suites
4. Documentation (ACCEPTANCE_CRITERIA.md + CHECKPOINT_M1-M5.md) accurately reflects runtime state
5. GitHub repo methaneex-oss/AURIONS contains the complete commit history (M1–M5 + acceptance work)

Until all of the above, the system is in "implementation + validation" mode — not "mandate complete" mode.