# Knowledge Integration — M4

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from datetime import datetime


@dataclass
class LearningRecord:
    """10 evaluation dimensions for every learning experience."""
    # 1. What was learned?
    learned_content: str
    # 2. Which model/source contributed the information?
    source_model: str
    # 3. What evidence supports the information?
    evidence: List[str]
    # 4. Was the information independently validated?
    independently_validated: bool
    # 5. Did other models agree or disagree? (1.0=full agreement, -1.0=contradiction)
    cross_model_agreement: float
    # 6. What assumptions were involved?
    assumptions: List[str]
    # 7. Under what circumstances is the information applicable?
    applicability_conditions: str
    # 8. Can the knowledge be generalized? (0.0-1.0)
    generalizability_score: float
    # 9. Does it contradict existing knowledge?
    contradicts_existing: bool
    # 10. How should it influence future reasoning and behaviour?
    influence_on_reasoning: str
    # Additional metadata
    metadata: Dict[str, str] = field(default_factory=dict)
    # Timestamp for tracking
    timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class ModelContribution:
    """Raw output from a specialized model — tracked separately from validated knowledge."""
    model_id: str
    task: str
    output: str
    confidence: float
    parameters: Dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class Observation:
    """Raw observation extracted from model outputs."""
    content: str
    source_model: str
    confidence: float
    context: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Hypothesis:
    """Hypothesis derived from model contributions — not yet validated."""
    proposition: str
    supporting_models: List[str] = field(default_factory=list)
    conflicting_models: List[str] = field(default_factory=list)
    confidence: float = 0.0
    assumptions: List[str] = field(default_factory=list)
    timestamp: datetime = field(default_factory=datetime.now)


@dataclass
class ValidatedKnowledge:
    """Knowledge validated through cross-model evaluation."""
    proposition: str
    confidence: float
    support_count: int
    contradict_count: int
    evidence: List[str] = field(default_factory=list)
    generalization_score: float = 0.0
    timestamp: datetime = field(default_factory=datetime.now)


class KnowledgeIntegrator:
    """Integrates model contributions into validated knowledge with provenance tracking."""

    def __init__(self):
        self.raw_outputs: List[ModelContribution] = []
        self.observations: List[Observation] = []
        self.hypotheses: List[Hypothesis] = []
        self.validated_knowledge: List[ValidatedKnowledge] = []
        self.persistent_memories: List[str] = []

    def ingest_model_output(self, output: ModelContribution) -> None:
        """Add raw model output to tracking — not yet validated knowledge."""
        self.raw_outputs.append(output)

    def derive_observations(self) -> List[Observation]:
        """Convert raw model outputs to observations."""
        observations = []
        for output in self.raw_outputs:
            obs = Observation(
                content=output.output,
                source_model=output.model_id,
                confidence=output.confidence,
                context={"task": output.task}
            )
            observations.append(obs)
        self.observations.extend(observations)
        return observations

    def derive_hypotheses(self) -> List[Hypothesis]:
        """Generate hypotheses from observations — not yet validated knowledge."""
        hypotheses = []
        # Group observations by topic/content similarity
        seen_content = set()
        for obs in self.observations:
            if obs.content in seen_content:
                continue
            seen_content.add(obs.content)
            hyp = Hypothesis(
                proposition=obs.content,
                supporting_models=[obs.source_model],
                conflicting_models=[],
                confidence=obs.confidence,
                assumptions=["Model output assumed factual"],
                timestamp=obs.timestamp
            )
            hypotheses.append(hyp)
        self.hypotheses.extend(hypotheses)
        return hypotheses

    def detect_contradictions(self) -> List[tuple]:
        """Detect contradictions between hypotheses."""
        contradictions = []
        for i, h1 in enumerate(self.hypotheses):
            for h2 in self.hypotheses[i+1:]:
                # Simple word-overlap contradiction detection
                words1 = set(h1.proposition.lower().split())
                words2 = set(h2.proposition.lower().split())
                overlap = words1.intersection(words2)
                if overlap and h1.proposition.lower() != h2.proposition.lower():
                    contradictions.append((h1.proposition, h2.proposition, len(overlap)))
        return contradictions

    def validate_knowledge(self) -> List[ValidatedKnowledge]:
        """Integrate hypotheses into validated knowledge with provenance tracking."""
        validated = []
        contradictions = self.detect_contradictions()
        contradiction_pairs = {(c[0], c[1]) for c in contradictions}

        for hyp in self.hypotheses:
            # Count supporting vs contradicting models
            support_count = len(hyp.supporting_models)
            contradict_count = len(hyp.conflicting_models)

            # Check if this hypothesis contradicts any other
            contradicts_existing = any(
                (hyp.proposition == c[0] or h2.proposition == c[1])
                for c in contradictions
                for h2 in [hyp]
            )

            # Calculate generalization score based on model agreement
            total_models = support_count + contradict_count
            generalization_score = 0.0
            if total_models > 0:
                generalization_score = support_count / total_models

            # Determine confidence based on agreement and evidence
            confidence = hyp.confidence * generalization_score

            knowledge = ValidatedKnowledge(
                proposition=hyp.proposition,
                confidence=confidence,
                support_count=support_count,
                contradict_count=contradict_count,
                evidence=hyp.assumptions,
                generalization_score=generalization_score,
                timestamp=hyp.timestamp
            )
            validated.append(knowledge)
        self.validated_knowledge.extend(validated)
        return validated

    def integrate_all(self) -> Dict[str, Any]:
        """Full knowledge integration pipeline."""
        self.derive_observations()
        self.derive_hypotheses()
        contradictions = self.detect_contradictions()
        validated = self.validate_knowledge()

        return {
            "raw_outputs": len(self.raw_outputs),
            "observations": len(self.observations),
            "hypotheses": len(self.hypotheses),
            "contradictions": len(contradictions),
            "validated_knowledge": len(validated),
            "contradiction_details": contradictions,
            "validated_knowledge_details": [
                {
                    "proposition": k.proposition,
                    "confidence": k.confidence,
                    "support_count": k.support_count,
                    "contradict_count": k.contradict_count,
                    "generalization_score": k.generalization_score
                }
                for k in validated
            ]
        }


# Global integrator instance
knowledge_integrator = KnowledgeIntegrator()