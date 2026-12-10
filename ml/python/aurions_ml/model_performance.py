"""Persistent, context-scoped evidence for choosing external model resources.

This module deliberately treats recorded outcomes as caller-classified evidence.
It does not claim autonomous evaluation or transfer between task domains.
"""
from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class ModelCandidate:
    model_ref: str


@dataclass(frozen=True)
class ModelScore:
    model_ref: str
    successes: int
    trials: int
    posterior_mean: float
    selection_score: float


def _validate_token(value: str, label: str, limit: int = 256) -> str:
    if not isinstance(value, str) or not value or len(value.encode("utf-8")) > limit:
        raise ValueError(f"{label} must be a non-empty string of at most {limit} UTF-8 bytes")
    if any(ord(char) < 32 for char in value):
        raise ValueError(f"{label} contains a control character")
    return value


class ModelPerformanceStore:
    """SQLite-backed model evidence; only exact task-domain evidence is used."""

    def __init__(self, database_path: str | Path):
        self.path = str(database_path)
        if self.path == ":memory:":
            raise ValueError("model performance requires a persistent SQLite database")
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS model_outcomes (
                    evaluation_ref TEXT PRIMARY KEY,
                    task_domain TEXT NOT NULL,
                    model_ref TEXT NOT NULL,
                    success INTEGER NOT NULL CHECK(success IN (0, 1)),
                    evaluator TEXT NOT NULL CHECK(evaluator = 'caller_classified'),
                    source_ref TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_model_outcomes_domain_model
                ON model_outcomes(task_domain, model_ref)
            """)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def record_outcome(
        self, *, evaluation_ref: str, task_domain: str, model_ref: str,
        success: bool, source_ref: str,
    ) -> bool:
        evaluation_ref = _validate_token(evaluation_ref, "evaluation_ref")
        task_domain = _validate_token(task_domain, "task_domain", 128)
        model_ref = _validate_token(model_ref, "model_ref")
        source_ref = _validate_token(source_ref, "source_ref")
        if type(success) is not bool:
            raise ValueError("success must be a boolean")
        with self._connect() as db:
            cursor = db.execute("""
                INSERT OR IGNORE INTO model_outcomes
                (evaluation_ref, task_domain, model_ref, success, evaluator, source_ref)
                VALUES (?, ?, ?, ?, 'caller_classified', ?)
            """, (evaluation_ref, task_domain, model_ref, int(success), source_ref))
            return cursor.rowcount == 1

    def scores(self, task_domain: str, candidates: Iterable[ModelCandidate]) -> list[ModelScore]:
        task_domain = _validate_token(task_domain, "task_domain", 128)
        refs = sorted({_validate_token(item.model_ref, "model_ref") for item in candidates})
        if not refs:
            raise ValueError("at least one model candidate is required")
        with self._connect() as db:
            rows = db.execute("""
                SELECT model_ref, SUM(success), COUNT(*)
                FROM model_outcomes
                WHERE task_domain = ? AND model_ref IN ({})
                GROUP BY model_ref
            """.format(",".join("?" for _ in refs)), (task_domain, *refs)).fetchall()
        history = {model: (int(successes or 0), int(trials)) for model, successes, trials in rows}
        total_trials = sum(trials for _, trials in history.values())
        result = []
        for model in refs:
            successes, trials = history.get(model, (0, 0))
            posterior = (successes + 1.0) / (trials + 2.0)  # Beta(1,1) prior
            # UCB exploration is local to this exact task domain.
            # Keep exploration meaningful without allowing a single sparse failure to dominate strong repeated evidence.
            exploration = 0.35 * math.sqrt(2.0 * math.log(total_trials + 1.0) / trials) if trials else float("inf")
            score = posterior + exploration
            result.append(ModelScore(model, successes, trials, posterior, score))
        return sorted(result, key=lambda item: (-item.selection_score, item.model_ref))

    def choose(self, task_domain: str, candidates: Iterable[ModelCandidate]) -> ModelScore:
        return self.scores(task_domain, candidates)[0]
