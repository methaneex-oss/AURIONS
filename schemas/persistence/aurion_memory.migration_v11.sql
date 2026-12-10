-- AURIONS additive migration v11 for aurion_memory.db.
-- Persist the precondition-based capability catalog used by cognition strategy discovery.
-- Runtime invocation remains restricted to trusted, allowlisted executors.

CREATE TABLE capability_catalog (
  capability_ref TEXT PRIMARY KEY,
  description TEXT NOT NULL,
  executor_ref TEXT NOT NULL,
  execution_kind TEXT NOT NULL CHECK(execution_kind='provider_instruction'),
  privacy_scope TEXT NOT NULL CHECK(privacy_scope IN ('any','public_only')),
  minimum_evidence INTEGER NOT NULL CHECK(minimum_evidence BETWEEN 0 AND 1000),
  active INTEGER NOT NULL CHECK(active IN (0,1)),
  created_at_ms INTEGER NOT NULL
) STRICT;
