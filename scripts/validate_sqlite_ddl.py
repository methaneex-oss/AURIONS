#!/usr/bin/env python3
"""Execute every proposed SQLite base schema and additive migration on host SQLite.

This is a host-side DDL/migration smoke gate. It does not establish Android/
Termux compatibility, crash safety, restore correctness, concurrency safety,
or application-level transaction/outbox behaviour.
"""
from __future__ import annotations

import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DDL = ROOT / "schemas" / "persistence"


def check_database(name: str, connection: sqlite3.Connection) -> None:
    connection.execute("PRAGMA foreign_keys = ON")
    enabled = connection.execute("PRAGMA foreign_keys").fetchone()[0]
    if enabled != 1:
        raise AssertionError(f"{name}: foreign-key enforcement is disabled")
    fk_errors = connection.execute("PRAGMA foreign_key_check").fetchall()
    if fk_errors:
        raise AssertionError(f"{name}: foreign_key_check failed: {fk_errors[:5]}")
    integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
    if integrity != "ok":
        raise AssertionError(f"{name}: integrity_check failed: {integrity}")


def execute_chain(name: str, files: list[str]) -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.execute("PRAGMA foreign_keys = ON")
    for filename in files:
        path = DDL / filename
        sql = path.read_text(encoding="utf-8")
        try:
            connection.executescript(sql)
        except sqlite3.Error as exc:
            raise AssertionError(f"{name}: {filename} failed: {exc}") from exc
        check_database(f"{name} after {filename}", connection)
    return connection


def require_columns(connection: sqlite3.Connection, table: str, expected: set[str]) -> None:
    actual = {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}
    missing = expected - actual
    if missing:
        raise AssertionError(f"{table}: missing columns {sorted(missing)}")

def validate_query_projection_inventory() -> None:
    """Require the field-level projection document to match every registry field inventory."""
    registry_path = ROOT / "schemas" / "command-query-registry.v1.json"
    projection_path = ROOT / "docs" / "planning" / "QUERY-PROJECTION-AND-PERSISTENCE-RECONCILIATION.md"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    projection = projection_path.read_text(encoding="utf-8")

    for query in registry["queries"]:
        query_type = query["query_type"]
        heading = "### `" + query_type + "`"
        section_start = projection.find(heading)
        if section_start < 0:
            raise AssertionError(f"{query_type}: missing field-level projection section")
        next_section = projection.find("\n### ", section_start + 1)
        section = projection[section_start:] if next_section < 0 else projection[section_start:next_section]
        documented: list[str] = []
        explicitly_unmapped: set[str] = set()
        for line in section.splitlines():
            field_match = re.match(r"^- `([^`]+)` → (.+)$", line)
            if not field_match:
                continue
            field_name, source = field_match.groups()
            documented.append(field_name)
            if source.startswith("**UNMAPPED"):
                explicitly_unmapped.add(field_name)

        duplicates = sorted({name for name in documented if documented.count(name) > 1})
        if duplicates:
            raise AssertionError(f"{query_type}: duplicate projection fields {duplicates}")

        expected = set(query.get("projection_resolved_fields", []))
        unresolved = set(query.get("projection_unresolved_fields", []))
        actual = set(documented)
        missing = sorted(expected - actual)
        unexpected = sorted(actual - expected - unresolved)
        unresolved_without_marker = sorted(unresolved - explicitly_unmapped)
        resolved_marked_unmapped = sorted(expected & explicitly_unmapped)
        if missing or unexpected or unresolved_without_marker or resolved_marked_unmapped:
            raise AssertionError(
                f"{query_type}: projection inventory mismatch; "
                f"missing={missing}, unexpected={unexpected}, "
                f"unresolved_without_explicit_marker={unresolved_without_marker}, "
                f"resolved_but_marked_unmapped={resolved_marked_unmapped}"
            )


def validate_query_projection_source_columns(
    store_name: str, connection: sqlite3.Connection
) -> None:
    """Check documented table.column projection sources against owning-store DDL."""
    registry_path = ROOT / "schemas" / "command-query-registry.v1.json"
    projection_path = ROOT / "docs" / "planning" / "QUERY-PROJECTION-AND-PERSISTENCE-RECONCILIATION.md"
    registry = json.loads(registry_path.read_text(encoding="utf-8"))
    projection = projection_path.read_text(encoding="utf-8")
    validate_query_projection_inventory()
    actual_tables = {
        row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
    }

    for query in registry["queries"]:
        query_type = query["query_type"]
        table_owners: dict[str, set[str]] = {}
        for binding in query.get("table_bindings", []):
            for table in binding.get("tables", []):
                table_owners.setdefault(table, set()).add(binding["store"])

        heading = "### `" + query_type + "`"
        section_start = projection.find(heading)
        if section_start < 0:
            raise AssertionError(f"{query_type}: missing field-level projection section")
        next_section = projection.find("\n### ", section_start + 1)
        section = projection[section_start:] if next_section < 0 else projection[section_start:next_section]
        for line in section.splitlines():
            field_match = re.match(r"^- `([^`]+)` → (.+)$", line)
            if not field_match:
                continue
            field_name, source = field_match.groups()
            if source.startswith("**UNMAPPED"):
                continue
            # Parenthetical text records a derivation/annotation (for
            # example an event type); relational sources occur before it.
            relational_source = re.sub(r"\([^)]*\)", "", source)
            source_matches = list(re.finditer(
                r"\b([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)\b",
                relational_source,
            ))
            for source_match in source_matches:
                table, column = source_match.groups()
                owners = table_owners.get(table, set())
                if not owners:
                    raise AssertionError(
                        f"{query_type}.{field_name}: source {table}.{column} "
                        "is absent from declared query table bindings"
                    )
                if store_name not in owners:
                    continue
                if table not in actual_tables:
                    raise AssertionError(
                        f"{query_type}.{field_name}: source table {table} "
                        f"is absent from {store_name} DDL"
                    )
                actual_columns = {
                    row[1] for row in connection.execute(f'PRAGMA table_info("{table}")')
                }
                if column not in actual_columns:
                    raise AssertionError(
                        f"{query_type}.{field_name}: source column {table}.{column} "
                        f"is absent from {store_name} DDL"
                    )


def expect_integrity_error(
    connection: sqlite3.Connection, label: str, statement: str, values: tuple = ()
) -> None:
    try:
        connection.execute(statement, values)
    except sqlite3.IntegrityError:
        return
    raise AssertionError(f"{label}: invalid row was accepted")



def test_sync_persistence(db: sqlite3.Connection) -> None:
    """Validate durable D-02 transport state and append-only lifecycle constraints."""
    expected_tables = {
        "sync_export_ledger", "sync_export_events", "sync_inbox_receipts",
        "sync_quarantined_envelopes", "sync_peer_acknowledgements",
        "sync_peer_checkpoints", "sync_causal_gap_events", "sync_conflict_records",
        "sync_conflict_resolutions", "sync_tombstone_records",
        "sync_tombstone_peer_receipts", "sync_restore_events",
    }
    actual = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not expected_tables <= actual:
        raise AssertionError(f"memory v10: missing sync tables {sorted(expected_tables-actual)}")
    source, target = bytes([101])*16, bytes([102])*16
    change, export_id, outbox_id = bytes([103])*16, bytes([104])*16, bytes([105])*16
    db.execute(
        "INSERT INTO outbox(outbox_id,message_id,destination,envelope_json,state,created_at_ms) VALUES(?,?,?,?,?,?)",
        (outbox_id,bytes([106])*16,"event-archive","{}","pending",10),
    )
    db.execute(
        """INSERT INTO sync_export_ledger
        (export_id,owner_ref,source_runtime_id,target_runtime_id,change_id,aggregate_type,
         aggregate_id,base_revision,aggregate_revision,source_sequence,schema_version,
         allowlist_version,payload_digest,envelope_digest,outbox_id,created_at_ms)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (export_id,"owner-1",source,target,change,"memory_record","mem-1",1,2,1,
         "sync.v2","allowlist.v1","a"*64,"b"*64,outbox_id,11),
    )
    db.execute("INSERT INTO sync_export_events VALUES(?,?,?,?,?,?)",
               (bytes([107])*16,export_id,1,"queued","c"*64,12))
    db.execute("INSERT INTO sync_export_events VALUES(?,?,?,?,?,?)",
               (bytes([108])*16,export_id,2,"exported","d"*64,13))
    expect_integrity_error(db,"invalid export transition",
        "INSERT INTO sync_export_events VALUES(?,?,?,?,?,?)",
        (bytes([109])*16,export_id,3,"queued","e"*64,14))
    db.execute("INSERT INTO sync_peer_acknowledgements VALUES(?,?,?,?,?,?,?)",
        (bytes([110])*16,export_id,target,change,"a"*64,"f"*64,15))
    expect_integrity_error(db,"peer acknowledgement digest mismatch",
        "INSERT INTO sync_peer_acknowledgements VALUES(?,?,?,?,?,?,?)",
        (bytes([111])*16,export_id,target,change,"0"*64,"f"*64,16))
    db.execute("INSERT INTO sync_export_events VALUES(?,?,?,?,?,?)",
        (bytes([112])*16,export_id,3,"acknowledged","1"*64,17))
    db.execute(
        """INSERT INTO sync_inbox_receipts
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (bytes([113])*16,source,target,change,"owner-1","memory_record","mem-1",1,2,
         "a"*64,"applied","2"*64,18,19),
    )
    expect_integrity_error(db,"duplicate inbox identity",
        "INSERT INTO sync_inbox_receipts VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (bytes([114])*16,source,target,change,"owner-1","memory_record","mem-1",1,2,
         "a"*64,"applied","2"*64,20,21))
    db.execute("INSERT INTO sync_quarantined_envelopes VALUES(?,?,?,?,?,?,?)",
        (bytes([115])*16,source,change,"0"*64,"identity_digest_mismatch","quarantine:1",22))
    db.execute("INSERT INTO sync_peer_checkpoints VALUES(?,?,?,?,?,?,?)",
        (bytes([116])*16,target,"memory-stream",2,change,"3"*64,23))
    expect_integrity_error(db,"non-monotonic peer checkpoint",
        "INSERT INTO sync_peer_checkpoints VALUES(?,?,?,?,?,?,?)",
        (bytes([117])*16,target,"memory-stream",1,None,"4"*64,24))
    gap=bytes([118])*16
    db.execute("INSERT INTO sync_causal_gap_events VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (bytes([119])*16,gap,1,"owner-1","memory_record","mem-1",source,
         bytes([120])*16,bytes([121])*16,"opened",None,25))
    db.execute("INSERT INTO sync_causal_gap_events VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (bytes([122])*16,gap,2,"owner-1","memory_record","mem-1",source,
         bytes([120])*16,bytes([121])*16,"resolved","resolution:1",26))
    expect_integrity_error(db,"causal gap cannot reopen",
        "INSERT INTO sync_causal_gap_events VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (bytes([123])*16,gap,3,"owner-1","memory_record","mem-1",source,
         bytes([120])*16,bytes([121])*16,"opened",None,27))
    conflict=bytes([124])*16
    db.execute("INSERT INTO sync_conflict_records VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (conflict,"owner-1","memory_record","mem-1",source,target,bytes([125])*16,
         bytes([126])*16,1,2,3,1,"allowlist.v1","classification.v1",28))
    db.execute("INSERT INTO sync_conflict_resolutions VALUES(?,?,?,?,?,?,?,?)",
        (bytes([127])*16,conflict,1,"owner-1","approval:1","5"*64,4,29))
    expect_integrity_error(db,"stale conflict revision",
        "INSERT INTO sync_conflict_resolutions VALUES(?,?,?,?,?,?,?,?)",
        (bytes([128])*16,conflict,2,"owner-1","approval:2","6"*64,5,30))
    tombstone=bytes([129])*16
    db.execute("INSERT INTO sync_tombstone_records VALUES(?,?,?,?,?,?,?,?,?,?,?)",
        (tombstone,bytes([130])*16,"owner-1","memory_record","mem-1",4,source,
         bytes([131])*16,"retention.v1",1000,31))
    db.execute("INSERT INTO sync_tombstone_peer_receipts VALUES(?,?,?,?,?)",
        (bytes([132])*16,tombstone,target,"7"*64,32))
    restore=bytes([133])*16
    db.execute("INSERT INTO sync_restore_events VALUES(?,?,?,?,?,?,?,?,?)",
        (bytes([134])*16,restore,1,source,"backup:1","started",5,0,33))
    db.execute("INSERT INTO sync_restore_events VALUES(?,?,?,?,?,?,?,?,?)",
        (bytes([135])*16,restore,2,source,"backup:1","replaying",5,3,34))
    expect_integrity_error(db,"restore before tombstone frontier",
        "INSERT INTO sync_restore_events VALUES(?,?,?,?,?,?,?,?,?)",
        (bytes([136])*16,restore,3,source,"backup:1","reconciled",5,4,35))
    db.execute("INSERT INTO sync_restore_events VALUES(?,?,?,?,?,?,?,?,?)",
        (bytes([137])*16,restore,3,source,"backup:1","reconciled",5,5,36))
    expect_integrity_error(db,"immutable export ledger",
        "UPDATE sync_export_ledger SET owner_ref='owner-2' WHERE export_id=?",(export_id,))
    expect_integrity_error(db,"append-only inbox receipt",
        "DELETE FROM sync_inbox_receipts WHERE receipt_id=?",(bytes([113])*16,))
    check_database("memory v10 sync persistence smoke",db)


def test_memory() -> None:
    db = execute_chain("memory", [
        "aurion_memory.base.sql",
        "aurion_memory.migration_v2.sql",
        "aurion_memory.migration_v3.sql",
        "aurion_memory.migration_v4.sql",
        "aurion_memory.migration_v5.sql",
        "aurion_memory.migration_v6.sql",
        "aurion_memory.migration_v7.sql",
        "aurion_memory.migration_v8.sql",
        "aurion_memory.migration_v9.sql",
        "aurion_memory.migration_v10.sql",
        "aurion_memory.migration_v11.sql",
    ])
    require_columns(db, "objective_records", {
        "objective_id", "owner_ref", "version", "success_evidence_json"
    })
    require_columns(db, "evidence_details", {
        "evidence_id", "owner_ref", "epistemic_status", "sensitivity"
    })
    require_columns(db, "goal_revision_objective_bindings", {
        "goal_id", "goal_revision", "owner_ref", "objective_id", "objective_version", "created_at_ms"
    })
    require_columns(db, "outbox", {
        "outbox_id", "message_id", "destination", "envelope_json", "state",
        "attempt_count", "next_attempt_at_ms", "created_at_ms", "published_at_ms",
        "last_error_ref",
    })
    require_columns(db, "environment_observations", {
        "observation_id", "owner_ref", "device_id", "environment_scope",
        "observed_at_ms", "recorded_at_ms", "source_id", "collection_method",
        "collector_version", "platform_context_json", "observed_facts_json",
        "sensitivity", "limitations_json", "validity_json",
    })
    require_columns(db, "capability_descriptors", {"descriptor_schema_version"})
    require_columns(db, "representations", {"method_version", "source_refs_json"})
    require_columns(db, "contexts", {"provenance_refs_json", "uncertainty_json"})
    require_columns(db, "memory_records", {"provenance_refs_json", "uncertainty_json"})
    require_columns(db, "predictions", {"conditions_json", "confidence", "evidence_refs_json"})
    require_columns(db, "capability_catalog", {
        "capability_ref", "description", "executor_ref", "execution_kind",
        "privacy_scope", "minimum_evidence", "active", "created_at_ms",
    })
    capability = (
        "strategy:ddl-smoke", "Evidence-backed answer strategy",
        "builtin:answer_with_evidence", "provider_instruction", "any", 1, 1, 1,
    )
    db.execute(
        """INSERT INTO capability_catalog
        (capability_ref,description,executor_ref,execution_kind,privacy_scope,
         minimum_evidence,active,created_at_ms)
        VALUES (?,?,?,?,?,?,?,?)""",
        capability,
    )
    for label, values in (
        ("capability executor kind", ("strategy:bad-kind","bad","builtin:bad","shell","any",0,1,2)),
        ("capability privacy scope", ("strategy:bad-scope","bad","builtin:bad","provider_instruction","private",0,1,2)),
        ("capability evidence bound", ("strategy:bad-evidence","bad","builtin:bad","provider_instruction","any",1001,1,2)),
        ("capability active flag", ("strategy:bad-active","bad","builtin:bad","provider_instruction","any",0,2,2)),
    ):
        expect_integrity_error(
            db, label,
            """INSERT INTO capability_catalog
            (capability_ref,description,executor_ref,execution_kind,privacy_scope,
             minimum_evidence,active,created_at_ms)
            VALUES (?,?,?,?,?,?,?,?)""",
            values,
        )
    require_columns(db, "plans", {"context_version_ref", "capability_epoch_digest"})
    require_columns(db, "learning_updates", {"owner_ref"})
    require_columns(db, "artifacts", {"owner_ref"})
    require_columns(db, "learning_update_details", {"experiment_id", "attempt_id", "evaluation_id"})
    require_columns(db, "evolution_proposals", {
        "owner_ref", "candidate_id", "source_learning_update_id", "source_experiment_id",
        "source_attempt_id", "learning_evaluation_id", "candidate_artifact_id",
        "candidate_artifact_sha256", "evolution_evaluation_id",
    })
    for table in (
        "learning_experiments", "learning_experiment_attempts",
        "learning_candidate_evaluations", "evolution_candidate_evaluations",
        "active_candidate_pointers", "candidate_pointer_history",
    ):
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
            raise AssertionError(f"memory: missing v8 model-lifecycle table {table}")
    for trigger in (
        "learning_experiments_owner_scope", "learning_candidate_evaluations_owner_scope",
        "learning_update_details_lineage_match", "evolution_proposals_model_lineage_match",
        "evolution_candidate_evaluations_owner_scope", "candidate_pointer_history_validate",
        "candidate_pointer_history_no_update", "candidate_pointer_history_no_delete",
        "active_candidate_pointer_insert_requires_history",
        "active_candidate_pointer_update_requires_history", "active_candidate_pointer_no_delete",
    ):
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' AND name=?", (trigger,)).fetchone():
            raise AssertionError(f"memory: missing v8 lifecycle trigger {trigger}")
    for table in (
        "world_entities", "world_relationships", "situation_snapshots",
        "affordance_hypotheses", "interaction_proposals", "interaction_outcomes",
    ):
        if not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone():
            raise AssertionError(f"memory: missing v4 table {table}")
    db.execute(
        """INSERT INTO objective_records
        (objective_id,owner_ref,version,statement,request_source_ref,status,
         success_evidence_json,constraints_json,assumptions_json,uncertainty_json,
         created_at_ms)
        VALUES ('obj-1','owner-1',1,'test objective','source-1','proposed',
                '[]','[]','[]','[]',1)"""
    )
    db.commit()
    # Aggregate and publication intent share one owning-store transaction.
    db.execute("BEGIN")
    db.execute(
        """INSERT INTO objective_records
        (objective_id,owner_ref,version,statement,request_source_ref,status,
         success_evidence_json,constraints_json,assumptions_json,uncertainty_json,
         created_at_ms)
        VALUES ('obj-rollback','owner-1',1,'rollback probe','source-1','proposed',
                '[]','[]','[]','[]',2)"""
    )
    db.execute(
        """INSERT INTO outbox
        (outbox_id,message_id,destination,envelope_json,state,created_at_ms)
        VALUES (?,?,?,?,?,?)""",
        (bytes([6]) * 16, bytes([7]) * 16, "event-archive", "{}", "pending", 2),
    )
    db.rollback()
    if db.execute("SELECT 1 FROM objective_records WHERE objective_id='obj-rollback'").fetchone():
        raise AssertionError("memory: aggregate survived rollback without its outbox")
    if db.execute("SELECT 1 FROM outbox WHERE message_id=?", (bytes([7]) * 16,)).fetchone():
        raise AssertionError("memory: outbox survived aggregate rollback")
    # Interaction outcomes must reference a proposal owned by the same owner.
    db.execute(
        """INSERT INTO interaction_proposals
        (interaction_id,owner_ref,objective_ref,actor_ref,target_refs_json,
         means_hypothesis_refs_json,proposed_effects_json,risk_assessment_json,
         precondition_evidence_refs_json,status,proposed_at_ms)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        ("interaction-1", "owner-1", "objective-1", "actor-1", "[]",
         "[]", "[]", "{}", "[]", "proposed", 4),
    )
    db.execute(
        """INSERT INTO interaction_outcomes
        (outcome_id,interaction_ref,owner_ref,result_status,observed_effects_json,
         evidence_refs_json,unresolved_effects_json,attribution_json,side_effects_json,
         observed_at_ms,recorded_at_ms)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        ("outcome-1", "interaction-1", "owner-1", "observed", "[]",
         "[]", "[]", "{}", "[]", 5, 5),
    )
    for interaction_ref, owner_ref, outcome_id in (
        ("missing-interaction", "owner-1", "outcome-missing"),
        ("interaction-1", "owner-2", "outcome-cross-owner"),
    ):
        try:
            db.execute(
                """INSERT INTO interaction_outcomes
                (outcome_id,interaction_ref,owner_ref,result_status,observed_effects_json,
                 evidence_refs_json,unresolved_effects_json,attribution_json,side_effects_json,
                 observed_at_ms,recorded_at_ms)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (outcome_id, interaction_ref, owner_ref, "observed", "[]",
                 "[]", "[]", "{}", "[]", 6, 6),
            )
        except sqlite3.IntegrityError:
            pass
        else:
            raise AssertionError(
                f"memory: invalid interaction outcome reference was accepted: {outcome_id}"
            )
    db.commit()
    # A new goal revision must bind to an exact objective revision owned by the same owner.
    goal_id = bytes([11]) * 16
    db.execute("BEGIN")
    db.execute(
        "INSERT INTO goals (goal_id,created_at_ms,updated_at_ms) VALUES (?,?,?)",
        (goal_id, 7, 7),
    )
    db.execute(
        """INSERT INTO goal_revision_objective_bindings
        (goal_id,goal_revision,owner_ref,objective_id,objective_version,created_at_ms)
        VALUES (?,?,?,?,?,?)""",
        (goal_id, 1, "owner-1", "obj-1", 1, 7),
    )
    db.execute(
        """INSERT INTO goal_revisions
        (goal_id,revision,description,state,priority,constraints_json,reason_ref,created_at_ms)
        VALUES (?,?,?,?,?,?,?,?)""",
        (goal_id, 1, "derived goal", "proposed", 0.5, "{}", "source-1", 7),
    )
    db.commit()
    if not db.execute(
        "SELECT 1 FROM goal_revision_objective_bindings WHERE goal_id=? AND objective_id='obj-1' AND objective_version=1",
        (goal_id,),
    ).fetchone():
        raise AssertionError("memory: exact objective binding was not persisted")

    # A new goal revision without a binding is rejected at insert time.
    unbound_goal_id = bytes([12]) * 16
    db.execute(
        "INSERT INTO goals (goal_id,created_at_ms,updated_at_ms) VALUES (?,?,?)",
        (unbound_goal_id, 8, 8),
    )
    try:
        db.execute(
            """INSERT INTO goal_revisions
            (goal_id,revision,description,state,priority,constraints_json,reason_ref,created_at_ms)
            VALUES (?,?,?,?,?,?,?,?)""",
            (unbound_goal_id, 1, "unbound goal", "proposed", 0.5, "{}", "source-1", 8),
        )
    except sqlite3.IntegrityError as exc:
        if "goal_revisions.objective_binding_required" not in str(exc):
            raise
    else:
        raise AssertionError("memory: new goal revision without objective binding was accepted")
    db.rollback()

    # A binding that crosses owner scope fails its deferred composite FK at commit.
    cross_owner_goal_id = bytes([13]) * 16
    db.execute("BEGIN")
    db.execute(
        "INSERT INTO goals (goal_id,created_at_ms,updated_at_ms) VALUES (?,?,?)",
        (cross_owner_goal_id, 9, 9),
    )
    db.execute(
        """INSERT INTO goal_revision_objective_bindings
        (goal_id,goal_revision,owner_ref,objective_id,objective_version,created_at_ms)
        VALUES (?,?,?,?,?,?)""",
        (cross_owner_goal_id, 1, "owner-2", "obj-1", 1, 9),
    )
    db.execute(
        """INSERT INTO goal_revisions
        (goal_id,revision,description,state,priority,constraints_json,reason_ref,created_at_ms)
        VALUES (?,?,?,?,?,?,?,?)""",
        (cross_owner_goal_id, 1, "cross-owner goal", "proposed", 0.5, "{}", "source-1", 9),
    )
    try:
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
    else:
        raise AssertionError("memory: cross-owner objective binding was accepted")
    # Query projection source columns are additive; legacy rows remain NULL and are
    # never assigned invented provenance, uncertainty or confidence.
    db.execute(
        """INSERT INTO environment_observations
        (observation_id,owner_ref,device_id,environment_scope,observed_at_ms,
         recorded_at_ms,source_id,collection_method,collector_version,
         platform_context_json,observed_facts_json,sensitivity,limitations_json,
         validity_json)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        ("obs-1","owner-1","00000000-0000-4000-8000-000000000001","device",
         10,11,"source:1","platform_probe","probe-v1","{}","[]",1,"[]",None),
    )
    if db.execute(
        "SELECT owner_ref,observed_facts_json FROM environment_observations WHERE observation_id='obs-1'"
    ).fetchone() != ("owner-1","[]"):
        raise AssertionError("memory: environment observation projection source did not round-trip")

    expect_integrity_error(
        db, "capability descriptor without schema version",
        """INSERT INTO capability_descriptors
        (capability_id,descriptor_version,provider_id,device_scope,discovery_epoch,
         descriptor_json,descriptor_sha256,status,source_ref,first_discovered_at_ms)
        VALUES (?,?,?,?,?,?,?,?,?,?)""",
        ("cap-test",1,"provider","device","epoch","{}","a"*64,"discovered","source",1),
    )
    db.execute(
        """INSERT INTO capability_descriptors
        (capability_id,descriptor_version,provider_id,device_scope,discovery_epoch,
         descriptor_json,descriptor_sha256,status,source_ref,first_discovered_at_ms,
         descriptor_schema_version)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        ("cap-test",1,"provider","device","epoch","{}","a"*64,"discovered","source",1,"1.0"),
    )

    experience_id = bytes([14]) * 16
    db.execute(
        """INSERT INTO experiences
        (experience_id,source_type,observed_at_ms,recorded_at_ms,content_ref,
         sensitivity,provenance_ref,retention_state)
        VALUES (?,?,?,?,?,?,?,?)""",
        (experience_id,"test",1,1,"artifact:test",0,"source:test","active"),
    )
    expect_integrity_error(
        db, "representation without method/source lineage",
        """INSERT INTO representations
        (representation_id,experience_id,representation_type,content_json,method,
         uncertainty_json,created_at_ms)
        VALUES (?,?,?,?,?,?,?)""",
        (bytes([15])*16,experience_id,"test","{}","method:test","{}",2),
    )
    db.execute(
        """INSERT INTO representations
        (representation_id,experience_id,representation_type,content_json,method,
         uncertainty_json,created_at_ms,method_version,source_refs_json)
        VALUES (?,?,?,?,?,?,?,?,?)""",
        (bytes([15])*16,experience_id,"test","{}","method:test","{}",2,"1.0",'["experience:test"]'),
    )

    expect_integrity_error(
        db, "context without provenance/uncertainty",
        """INSERT INTO contexts
        (context_id,version,scope,valid_from_ms,attributes_json,provenance_ref,created_at_ms)
        VALUES (?,?,?,?,?,?,?)""",
        (bytes([16])*16,1,"owner",1,"{}","source:test",2),
    )
    db.execute(
        """INSERT INTO contexts
        (context_id,version,scope,valid_from_ms,attributes_json,provenance_ref,
         created_at_ms,provenance_refs_json,uncertainty_json)
        VALUES (?,?,?,?,?,?,?,?,?)""",
        (bytes([16])*16,1,"owner",1,"{}","source:test",2,'["source:test"]',"{}"),
    )

    expect_integrity_error(
        db, "memory record without provenance/uncertainty",
        """INSERT INTO memory_records
        (memory_id,memory_type,content_ref,summary,sensitivity,status,created_at_ms,updated_at_ms)
        VALUES (?,?,?,?,?,?,?,?)""",
        (bytes([17])*16,"semantic","artifact:test","test",0,"active",2,2),
    )
    db.execute(
        """INSERT INTO memory_records
        (memory_id,memory_type,content_ref,summary,sensitivity,status,created_at_ms,
         updated_at_ms,provenance_refs_json,uncertainty_json)
        VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (bytes([17])*16,"semantic","artifact:test","test",0,"active",2,2,'["source:test"]',"{}"),
    )

    expect_integrity_error(
        db, "prediction without conditions/evidence",
        """INSERT INTO predictions
        (prediction_id,subject_ref,expected_outcome_json,evaluation_criteria_json,
         created_at_ms,status)
        VALUES (?,?,?,?,?,?)""",
        (bytes([18])*16,"subject:test","{}","{}",2,"open"),
    )
    db.execute(
        """INSERT INTO predictions
        (prediction_id,subject_ref,expected_outcome_json,evaluation_criteria_json,
         horizon_end_ms,created_at_ms,status,conditions_json,confidence,evidence_refs_json)
        VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (bytes([18])*16,"subject:test","{}","{}",10,2,"open","{}",0.6,'["evidence:test"]'),
    )

    # PR-19/PR-20 lifecycle: bind one exact update -> experiment -> attempt/job
    # -> candidate artifact -> held-out evaluation -> evolution candidate.
    owner = "owner-model"
    ids = {name: bytes([number]) * 16 for name, number in {
        "update": 60, "experiment": 61, "attempt": 62, "job": 63,
        "evaluation": 64, "proposal": 65, "candidate": 66,
        "evolution_evaluation": 67, "transition": 68,
    }.items()}
    digests = {
        "baseline": "1" * 64, "dataset": "2" * 64, "protocol": "3" * 64,
        "training": "4" * 64, "initialization": "5" * 64, "architecture": "6" * 64,
        "tokenizer": "7" * 64, "candidate": "8" * 64, "regression": "9" * 64,
        "metrics": "a" * 64, "results": "b" * 64, "unseen": "c" * 64,
        "evolution_report": "d" * 64,
    }
    artifact_ids = {name: bytes([70 + index]) * 16 for index, name in enumerate(digests)}
    for name, artifact_id in artifact_ids.items():
        db.execute(
            """INSERT INTO artifacts
            (artifact_id,artifact_kind,logical_name,sha256,byte_size,media_type,storage_uri,
             producer_id,producer_version,provenance_ref,sensitivity,retention_class,
             validation_state,availability_state,deletion_state,created_at_ms,updated_at_ms,owner_ref)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (artifact_id,name,name,digests[name],128,"application/octet-stream",
             "artifact-store:"+name,"ddl-smoke","1.0","provenance:"+name,0,"project-retained",
             "validated","available","active",100,100,owner),
        )
    db.execute(
        """INSERT INTO learning_updates
        (learning_update_id,mechanism,state,evidence_ref,created_at_ms,updated_at_ms,owner_ref)
        VALUES (?,?,?,?,?,?,?)""",
        (ids["update"],"primary_model","proposed","evidence:model",101,101,owner),
    )
    db.execute(
        """INSERT INTO learning_update_details
        (learning_update_id,update_kind,hypothesis_json,scope_json,evidence_refs_json,
         baseline_artifact_id,candidate_artifact_id,evaluation_protocol_artifact_id,created_at_ms)
        VALUES (?,?,?,?,?,?,?,?,?)""",
        (ids["update"],"model_training",'{"hypothesis":"smoke"}','{"scope":"model"}','[]',
         artifact_ids["baseline"],artifact_ids["candidate"],artifact_ids["protocol"],101),
    )
    db.execute(
        """INSERT INTO learning_experiments
        (experiment_id,learning_update_id,owner_ref,baseline_artifact_id,dataset_manifest_artifact_id,
         protocol_artifact_id,training_manifest_artifact_id,initialization_artifact_id,
         architecture_config_artifact_id,tokenizer_artifact_id,initialization_method,
         dataset_split_ref,code_revision,configuration_digest,random_seed,resource_budget_json,
         deadline_at_ms,created_at_ms)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (ids["experiment"],ids["update"],owner,artifact_ids["baseline"],artifact_ids["dataset"],
         artifact_ids["protocol"],artifact_ids["training"],artifact_ids["initialization"],
         artifact_ids["architecture"],artifact_ids["tokenizer"],"random_initialization",
         "split:train-validation","commit:fixture","e"*64,"42",'{"cpu_ms":1000}',200,102),
    )
    db.execute(
        """INSERT INTO learning_experiment_attempts
        (attempt_id,experiment_id,learning_update_id,owner_ref,job_id,attempt_number,
         configuration_digest,state,started_at_ms,finished_at_ms,candidate_artifact_id)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (ids["attempt"],ids["experiment"],ids["update"],owner,ids["job"],1,"e"*64,
         "completed",103,104,artifact_ids["candidate"]),
    )
    db.execute(
        """INSERT INTO learning_candidate_evaluations
        (evaluation_id,learning_update_id,experiment_id,attempt_id,owner_ref,
         candidate_artifact_id,candidate_artifact_sha256,baseline_artifact_id,baseline_artifact_sha256,
         dataset_manifest_artifact_id,dataset_manifest_sha256,evaluation_protocol_artifact_id,
         evaluation_protocol_sha256,regression_suite_artifact_id,metrics_artifact_id,
         regression_results_artifact_id,unseen_controls_artifact_id,report_digest,status,evaluated_at_ms)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (ids["evaluation"],ids["update"],ids["experiment"],ids["attempt"],owner,
         artifact_ids["candidate"],digests["candidate"],artifact_ids["baseline"],digests["baseline"],
         artifact_ids["dataset"],digests["dataset"],artifact_ids["protocol"],digests["protocol"],
         artifact_ids["regression"],artifact_ids["metrics"],artifact_ids["results"],
         artifact_ids["unseen"],"f"*64,"passed",105),
    )
    db.execute(
        """UPDATE learning_update_details SET experiment_id=?,attempt_id=?,evaluation_id=?
        WHERE learning_update_id=?""",
        (ids["experiment"],ids["attempt"],ids["evaluation"],ids["update"]),
    )
    db.execute(
        """INSERT INTO evolution_proposals
        (proposal_id,target_mechanism,description,evidence_refs_json,impact_risk_json,
         candidate_artifact_ref,evaluation_ref,state,created_at_ms,updated_at_ms,
         owner_ref,candidate_id,source_learning_update_id,source_experiment_id,source_attempt_id,
         learning_evaluation_id,candidate_artifact_id,candidate_artifact_sha256)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (ids["proposal"],"primary_model","model candidate","[]","{}","artifact:candidate",
         "evaluation:learning","proposed",106,106,owner,ids["candidate"],ids["update"],
         ids["experiment"],ids["attempt"],ids["evaluation"],artifact_ids["candidate"],digests["candidate"]),
    )
    db.execute(
        """INSERT INTO evolution_candidate_evaluations
        (evaluation_id,proposal_id,candidate_id,owner_ref,artifact_id,artifact_sha256,
         baseline_artifact_id,baseline_artifact_sha256,evaluation_protocol_artifact_id,
         evaluation_protocol_sha256,report_artifact_id,report_digest,status,evaluated_at_ms)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (ids["evolution_evaluation"],ids["proposal"],ids["candidate"],owner,
         artifact_ids["candidate"],digests["candidate"],artifact_ids["baseline"],digests["baseline"],
         artifact_ids["protocol"],digests["protocol"],artifact_ids["evolution_report"],"f"*64,"passed",107),
    )
    # The history row is inserted before the active pointer in the same local transaction.
    db.execute(
        """INSERT INTO candidate_pointer_history
        (transition_id,owner_ref,target_mechanism,revision,previous_revision,operation_type,
         proposal_id,previous_candidate_id,new_candidate_id,previous_artifact_id,new_artifact_id,
         artifact_sha256,approval_ref,operation_id,operation_digest,learning_evaluation_id,
         evolution_evaluation_id,occurred_at_ms)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (ids["transition"],owner,"primary_model",1,0,"activate",ids["proposal"],None,
         ids["candidate"],None,artifact_ids["candidate"],digests["candidate"],"approval:smoke",
         bytes([69])*16,"f"*64,ids["evaluation"],ids["evolution_evaluation"],108),
    )
    db.execute(
        """INSERT INTO active_candidate_pointers
        (owner_ref,target_mechanism,revision,candidate_id,proposal_id,artifact_id,artifact_sha256,updated_at_ms)
        VALUES (?,?,?,?,?,?,?,?)""",
        (owner,"primary_model",1,ids["candidate"],ids["proposal"],artifact_ids["candidate"],digests["candidate"],108),
    )
    expect_integrity_error(
        db,"active pointer revision without matching history",
        "UPDATE active_candidate_pointers SET revision=2 WHERE owner_ref=? AND target_mechanism=?",
        (owner,"primary_model"),
    )
    expect_integrity_error(
        db,"active pointer deletion",
        "DELETE FROM active_candidate_pointers WHERE owner_ref=? AND target_mechanism=?",
        (owner,"primary_model"),
    )
    expect_integrity_error(
        db,"candidate pointer history update",
        "UPDATE candidate_pointer_history SET artifact_sha256=? WHERE transition_id=?",
        ("0"*64,ids["transition"]),
    )
    expect_integrity_error(
        db,"candidate pointer history deletion",
        "DELETE FROM candidate_pointer_history WHERE transition_id=?",
        (ids["transition"],),
    )
    # Owner scope is not inferred from the referenced update or artifact.
    expect_integrity_error(
        db,"experiment crossing owner scope",
        """INSERT INTO learning_experiments
        (experiment_id,learning_update_id,owner_ref,baseline_artifact_id,dataset_manifest_artifact_id,
         protocol_artifact_id,training_manifest_artifact_id,initialization_artifact_id,
         architecture_config_artifact_id,tokenizer_artifact_id,initialization_method,
         dataset_split_ref,code_revision,configuration_digest,random_seed,resource_budget_json,
         deadline_at_ms,created_at_ms)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (bytes([90])*16,ids["update"],"owner-other",artifact_ids["baseline"],artifact_ids["dataset"],
         artifact_ids["protocol"],artifact_ids["training"],artifact_ids["initialization"],
         artifact_ids["architecture"],artifact_ids["tokenizer"],"random_initialization",
         "split:train-validation","commit:fixture","e"*64,"42",'{"cpu_ms":1000}',200,109),
    )

    validate_query_projection_source_columns("aurion_memory.db", db)
    check_database("memory smoke insert", db)


    require_columns(db, "dataset_manifests", {
        "manifest_id", "owner_ref", "model_family_ref", "training_purpose",
        "manifest_digest", "rights_policy_snapshot_digest", "preprocessing_config_digest",
        "deduplication_report_ref", "quality_report_ref", "language_domain_classification_ref",
        "curriculum_config_ref", "curriculum_config_digest", "lifecycle", "derived_artifact_refs_json",
    })
    require_columns(db, "dataset_manifest_sources", {
        "manifest_id", "source_ref", "source_content_sha256", "authorization_id",
        "authorization_record_digest", "license_or_terms_digest", "owner_ref", "transformation_lineage_refs_json",
    })
    require_columns(db, "dataset_manifest_seals", {
        "manifest_id", "manifest_digest", "authorization_check_digest", "sealed_at_ms",
    })
    require_columns(db, "dataset_admission_decisions", {
        "admission_id", "manifest_id", "outcome", "denial_reason", "evidence_refs_json",
    })
    require_columns(db, "dataset_revocation_impacts", {
        "impact_id", "authorization_id", "authorization_record_digest",
        "operation_ref", "findings_digest", "influence_state", "disposition",
    })
    manifest_id = bytes([31]) * 16
    manifest_digest = "a" * 64
    db.execute(
        """INSERT INTO dataset_manifests
        (manifest_id,schema_version,owner_ref,model_family_ref,training_purpose,
         model_generation_ref,tokenizer_artifact_ref,manifest_artifact_ref,preprocessing_pipeline_ref,
         preprocessing_config_digest,deduplication_report_ref,quality_report_ref,
         language_domain_classification_ref,curriculum_config_ref,curriculum_config_digest,
         rights_policy_snapshot_ref,rights_policy_snapshot_digest,manifest_digest,lifecycle,
         derived_artifact_refs_json,authorization_evaluated_at_ms,created_at_ms)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (manifest_id,"1.0","owner-dataset","model-family","foundation_pretraining",
         "generation-1","artifact:tokenizer","artifact:manifest","pipeline:v1","1"*64,
         "dedup:v1","quality:v1","language:v1","curriculum:v1","2"*64,
         "rights-policy:v1","b"*64,manifest_digest,"sealed",'["artifact:derived"]',10,11),
    )
    db.execute(
        """INSERT INTO dataset_manifest_sources
        (manifest_id,source_ref,source_content_sha256,authorization_id,
         authorization_record_digest,license_or_terms_digest,source_artifact_ref,
         transformation_lineage_refs_json,owner_ref,model_family_ref)
        VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (manifest_id,"source:one","c"*64,bytes([32])*16,"d"*64,"e"*64,
         "artifact:source","[]","owner-dataset","model-family"),
    )
    for split_type in ("train","validation","held_out"):
        db.execute(
            """INSERT INTO dataset_manifest_splits
            (manifest_id,split_type,split_ref,split_digest) VALUES (?,?,?,?)""",
            (manifest_id,split_type,"split:"+split_type,"f"*64),
        )
    db.execute(
        """INSERT INTO dataset_manifest_seals
        (manifest_id,manifest_digest,authorization_check_digest,sealed_at_ms,supervisor_ref)
        VALUES (?,?,?,?,?)""",
        (manifest_id,manifest_digest,"1"*64,12,"dataset-supervisor"),
    )
    db.execute(
        """INSERT INTO dataset_admission_decisions
        (admission_id,manifest_id,owner_ref,model_family_ref,training_purpose,outcome,
         denial_reason,authorization_id,policy_version_ref,worker_job_ref,evidence_refs_json,checked_at_ms)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        (bytes([33])*16,manifest_id,"owner-dataset","model-family","foundation_pretraining",
         "blocked","revoked",bytes([32])*16,"policy:v1",None,'["revocation:one"]',13),
    )
    db.commit()
    expect_integrity_error(
        db, "memory immutable dataset manifest",
        "UPDATE dataset_manifests SET manifest_digest=? WHERE manifest_id=?",
        ("2"*64,manifest_id),
    )
    expect_integrity_error(
        db, "memory immutable dataset source membership",
        "DELETE FROM dataset_manifest_sources WHERE manifest_id=?",
        (manifest_id,),
    )
    bad_manifest = bytes([34]) * 16
    db.execute(
        """INSERT INTO dataset_manifests
        (manifest_id,schema_version,owner_ref,model_family_ref,training_purpose,
         model_generation_ref,tokenizer_artifact_ref,manifest_artifact_ref,preprocessing_pipeline_ref,
         preprocessing_config_digest,deduplication_report_ref,quality_report_ref,
         language_domain_classification_ref,curriculum_config_ref,curriculum_config_digest,
         rights_policy_snapshot_ref,rights_policy_snapshot_digest,manifest_digest,lifecycle,
         derived_artifact_refs_json,authorization_evaluated_at_ms,created_at_ms)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (bad_manifest,"1.0","owner-dataset","model-family","foundation_pretraining",
         "generation-1","artifact:tokenizer","artifact:manifest:bad","pipeline:v1","1"*64,
         "dedup:v1","quality:v1","language:v1","curriculum:v1","2"*64,
         "rights-policy:v1","b"*64,"2"*64,"sealed",'[]',14,14),
    )
    db.execute(
        """INSERT INTO dataset_manifest_sources
        (manifest_id,source_ref,source_content_sha256,authorization_id,
         authorization_record_digest,license_or_terms_digest,source_artifact_ref,
         transformation_lineage_refs_json,owner_ref,model_family_ref)
        VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (bad_manifest,"source:bad","3"*64,bytes([35])*16,"4"*64,"5"*64,
         "artifact:source:bad","[]","owner-dataset","model-family"),
    )
    db.execute(
        """INSERT INTO dataset_manifest_splits
        (manifest_id,split_type,split_ref,split_digest) VALUES (?,?,?,?)""",
        (bad_manifest,"train","split:train","f"*64),
    )
    expect_integrity_error(
        db, "memory reject incomplete dataset manifest seal",
        """INSERT INTO dataset_manifest_seals
        (manifest_id,manifest_digest,authorization_check_digest,sealed_at_ms,supervisor_ref)
        VALUES (?,?,?,?,?)""",
        (bad_manifest,"2"*64,"1"*64,15,"dataset-supervisor"),
    )
    expect_integrity_error(
        db, "memory reject admission without sealed manifest",
        """INSERT INTO dataset_admission_decisions
        (admission_id,manifest_id,owner_ref,model_family_ref,training_purpose,outcome,
         denial_reason,authorization_id,policy_version_ref,worker_job_ref,evidence_refs_json,checked_at_ms)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        (bytes([36])*16,bad_manifest,"owner-dataset","model-family","foundation_pretraining",
         "admitted",None,bytes([35])*16,"policy:v1","job:bad","[]",16),
    )
    db.commit()
    check_database("memory dataset-rights smoke insert", db)
    test_sync_persistence(db)
    db.close()


def test_events() -> None:
    db = execute_chain("events", [
        "aurion_events.base.sql",
        "aurion_events.migration_v2.sql",
        "aurion_events.migration_v3.sql",
        "aurion_events.migration_v4.sql",
        "aurion_events.migration_v5.sql", "aurion_events.migration_v6.sql",
    ])
    require_columns(db, "task_runs", {"revision", "owner_id", "failure_ref"})
    require_columns(db, "operation_details", {"policy_decision_ref"})
    require_columns(db, "operation_steps", {
        "step_key", "target_store", "idempotency_key", "request_digest",
        "expected_revision", "result_digest", "started_at_ms", "completed_at_ms",
        "compensation_for_step_number",
    })
    require_columns(db, "recovery_journal", {"operation_step_id"})
    required = (
        "task_run_id", "task_definition_ref", "state", "priority",
        "budget_json", "created_at_ms", "updated_at_ms",
    )
    values = (bytes([1]) * 16, "task-definition", "queued", 1.0, "{}", 1, 1)
    placeholders = ",".join("?" for _ in required)
    try:
        db.execute(
            f"INSERT INTO task_runs ({','.join(required)}) VALUES ({placeholders})",
            values,
        )
    except sqlite3.IntegrityError as exc:
        if "task_runs.owner_id_required" not in str(exc):
            raise
    else:
        raise AssertionError("events: ownerless new task row was accepted")
    db.execute(
        f"INSERT INTO task_runs ({','.join(required)},owner_id) "
        f"VALUES ({placeholders},?)",
        (*values, "owner-1"),
    )
    try:
        db.execute(
            "UPDATE task_runs SET owner_id='owner-2' WHERE task_run_id=?",
            (bytes([1]) * 16,),
        )
    except sqlite3.IntegrityError as exc:
        if "task_runs.owner_id_immutable" not in str(exc):
            raise
    else:
        raise AssertionError("events: bound task owner was reassigned")
    # The store assigns the append sequence; callers do not supply it.
    db.execute(
        """INSERT INTO events
        (event_id,message_id,message_type,contract_version,producer_component,
         producer_instance_id,correlation_id,occurred_at_ms,recorded_at_ms,
         payload_json,payload_digest,sensitivity,retention_class)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (bytes([2]) * 16, bytes([3]) * 16, "test.event.v1", "1.0",
         "ddl-smoke", bytes([4]) * 16, bytes([5]) * 16, 1, 1, "{}", "a" * 64,
         0, "operational"),
    )
    sequence = db.execute("SELECT event_sequence FROM events").fetchone()[0]
    if sequence != 1:
        raise AssertionError(f"events: expected first store-assigned sequence 1, got {sequence}")

    # Cross-store evolution sagas require ordered, immutable, idempotent steps.
    operation_id = bytes([40]) * 16
    expect_integrity_error(
        db, "saga operation missing idempotency key",
        """INSERT INTO operations
        (operation_id,operation_type,state,created_at_ms,updated_at_ms)
        VALUES (?,?,?,?,?)""",
        (bytes([39])*16,"evolution.candidate.activate","proposed",9,9),
    )
    expect_integrity_error(
        db, "saga operation empty idempotency key",
        """INSERT INTO operations
        (operation_id,operation_type,state,idempotency_key,created_at_ms,updated_at_ms)
        VALUES (?,?,?,?,?,?)""",
        (bytes([38])*16,"evolution.candidate.activate","proposed","",9,9),
    )
    db.execute(
        """INSERT INTO operations
        (operation_id,operation_type,state,idempotency_key,created_at_ms,updated_at_ms)
        VALUES (?,?,?,?,?,?)""",
        (operation_id,"evolution.candidate.activate","proposed","saga-idem-1",10,10),
    )
    expect_integrity_error(
        db, "duplicate saga operation idempotency key",
        """INSERT INTO operations
        (operation_id,operation_type,state,idempotency_key,created_at_ms,updated_at_ms)
        VALUES (?,?,?,?,?,?)""",
        (bytes([37])*16,"evolution.candidate.activate","proposed","saga-idem-1",10,10),
    )
    step_columns = (
        "operation_step_id,operation_id,step_number,action_id,state,updated_at_ms,"
        "step_key,target_store,idempotency_key,request_digest,expected_revision,started_at_ms"
    )
    step_values = (
        bytes([41])*16,operation_id,0,bytes([42])*16,"pending",11,
        "governance.authorize","aurion_governance.db",
        "saga-idem-1:governance.authorize","a"*64,3,11
    )
    step_placeholders = ",".join("?" for _ in step_values)
    expect_integrity_error(
        db, "saga step without stable identity/idempotency",
        """INSERT INTO operation_steps
        (operation_step_id,operation_id,step_number,action_id,state,updated_at_ms)
        VALUES (?,?,?,?,?,?)""",
        (bytes([43])*16,operation_id,1,bytes([44])*16,"pending",11),
    )
    db.execute(
        f"INSERT INTO operation_steps ({step_columns}) VALUES ({step_placeholders})",
        step_values,
    )
    expect_integrity_error(
        db, "duplicate saga step key",
        """INSERT INTO operation_steps
        (operation_step_id,operation_id,step_number,action_id,state,updated_at_ms,
         step_key,target_store,idempotency_key,request_digest)
        VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (bytes([45])*16,operation_id,1,bytes([46])*16,"pending",12,
         "governance.authorize","aurion_governance.db",
         "saga-idem-1:governance.authorize:retry","b"*64),
    )
    expect_integrity_error(
        db, "duplicate target-store saga idempotency key",
        """INSERT INTO operation_steps
        (operation_step_id,operation_id,step_number,action_id,state,updated_at_ms,
         step_key,target_store,idempotency_key,request_digest)
        VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (bytes([47])*16,operation_id,1,bytes([48])*16,"pending",12,
         "governance.audit","aurion_governance.db",
         "saga-idem-1:governance.authorize","b"*64),
    )
    expect_integrity_error(
        db, "saga step identity mutation",
        "UPDATE operation_steps SET step_key='rewritten' WHERE operation_step_id=?",
        (bytes([41])*16,),
    )
    expect_integrity_error(
        db, "saga step history deletion",
        "DELETE FROM operation_steps WHERE operation_step_id=?",
        (bytes([41])*16,),
    )
    expect_integrity_error(
        db, "saga terminal state without completion timestamp",
        "UPDATE operation_steps SET state='succeeded',started_at_ms=NULL,completed_at_ms=12 WHERE operation_step_id=?",
        (bytes([41])*16,),
    )
    db.execute(
        """UPDATE operation_steps
        SET state='succeeded',started_at_ms=11,completed_at_ms=12,result_ref='approval:receipt',
            result_digest=?
        WHERE operation_step_id=?""",
        ("c"*64,bytes([41])*16),
    )
    expect_integrity_error(
        db, "saga recovery journal without step binding",
        """INSERT INTO recovery_journal
        (journal_id,operation_id,phase,local_store,intended_transition,state,
         created_at_ms,updated_at_ms)
        VALUES (?,?,?,?,?,?,?,?)""",
        (bytes([49])*16,operation_id,"governance","aurion_governance.db",
         "approval_committed","applied",12,12),
    )
    expect_integrity_error(
        db, "recovery journal local store differs from saga step target",
        """INSERT INTO recovery_journal
        (journal_id,operation_id,phase,local_store,intended_transition,state,
         created_at_ms,updated_at_ms,operation_step_id)
        VALUES (?,?,?,?,?,?,?,?,?)""",
        (bytes([50])*16,operation_id,"memory","aurion_memory.db",
         "memory_commit","applied",12,12,bytes([41])*16),
    )
    db.execute(
        """INSERT INTO recovery_journal
        (journal_id,operation_id,phase,local_store,intended_transition,state,
         created_at_ms,updated_at_ms,operation_step_id)
        VALUES (?,?,?,?,?,?,?,?,?)""",
        (bytes([49])*16,operation_id,"governance","aurion_governance.db",
         "approval_committed","applied",12,12,bytes([41])*16),
    )

    # Saga identity and recovery linkage must not be mutable after creation.
    expect_integrity_error(
        db, "saga operation type downgrade bypass",
        "UPDATE operations SET operation_type='ordinary.operation' WHERE operation_id=?",
        (operation_id,),
    )
    expect_integrity_error(
        db, "saga idempotency key rewrite",
        "UPDATE operations SET idempotency_key='rewritten' WHERE operation_id=?",
        (operation_id,),
    )
    expect_integrity_error(
        db, "saga operation history deletion",
        "DELETE FROM operations WHERE operation_id=?",
        (operation_id,),
    )
    expect_integrity_error(
        db, "recovery journal store reassignment",
        "UPDATE recovery_journal SET local_store='aurion_memory.db' WHERE journal_id=?",
        (bytes([49])*16,),
    )
    expect_integrity_error(
        db, "recovery journal step unlink",
        "UPDATE recovery_journal SET operation_step_id=NULL WHERE journal_id=?",
        (bytes([49])*16,),
    )
    expect_integrity_error(
        db, "recovery journal saga history deletion",
        "DELETE FROM recovery_journal WHERE journal_id=?",
        (bytes([49])*16,),
    )
    expect_integrity_error(
        db, "terminal saga step inserted without timestamps",
        """INSERT INTO operation_steps
        (operation_step_id,operation_id,step_number,action_id,state,updated_at_ms,
         step_key,target_store,idempotency_key,request_digest)
        VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (bytes([51])*16,operation_id,2,bytes([52])*16,"succeeded",13,
         "memory.activate","aurion_memory.db","saga-idem-1:memory.activate","d"*64),
    )
    expect_integrity_error(
        db, "compensation step references nonexistent prior step",
        """INSERT INTO operation_steps
        (operation_step_id,operation_id,step_number,action_id,state,updated_at_ms,
         step_key,target_store,idempotency_key,request_digest,compensation_for_step_number)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (bytes([53])*16,operation_id,2,bytes([54])*16,"pending",13,
         "governance.compensate","aurion_governance.db",
         "saga-idem-1:governance.compensate","e"*64,99),
    )
    expect_integrity_error(
        db, "compensation step cannot cross target stores",
        """INSERT INTO operation_steps
        (operation_step_id,operation_id,step_number,action_id,state,updated_at_ms,
         step_key,target_store,idempotency_key,request_digest,compensation_for_step_number)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (bytes([55])*16,operation_id,2,bytes([56])*16,"pending",13,
         "memory.compensate","aurion_memory.db",
         "saga-idem-1:memory.compensate","f"*64,0),
    )
    db.execute(
        """INSERT INTO operation_steps
        (operation_step_id,operation_id,step_number,action_id,state,updated_at_ms,
         step_key,target_store,idempotency_key,request_digest,compensation_for_step_number)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (bytes([57])*16,operation_id,1,bytes([58])*16,"pending",13,
         "governance.compensate","aurion_governance.db",
         "saga-idem-1:governance.compensate","1"*64,0),
    )
    db.execute(
        """INSERT INTO operation_steps
        (operation_step_id,operation_id,step_number,action_id,state,updated_at_ms,
         step_key,target_store,idempotency_key,request_digest,started_at_ms,completed_at_ms)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        (bytes([59])*16,operation_id,2,bytes([60])*16,"succeeded",14,
         "memory.evaluate","aurion_memory.db","saga-idem-1:memory.evaluate","2"*64,13,14),
    )
    db.commit()
    validate_query_projection_source_columns("aurion_events.db", db)
    check_database("events smoke insert", db)
    db.close()


def test_governance() -> None:
    db = execute_chain("governance", [
        "aurion_governance.base.sql", "aurion_governance.migration_v2.sql",
        "aurion_governance.migration_v3.sql", "aurion_governance.migration_v4.sql",
        "aurion_governance.migration_v5.sql",
    ])
    require_columns(db, "outbox", {
        "outbox_id", "message_id", "destination", "envelope_json", "state",
        "attempt_count", "next_attempt_at_ms", "created_at_ms", "published_at_ms",
        "last_error_ref",
    })
    require_columns(db, "permissions", {
        "owner_ref", "status", "approval_ref", "policy_version_ref"
    })
    require_columns(db, "governance_audit", {
        "owner_ref", "evidence_refs_json", "correlation_id"
    })
    require_columns(db, "data_disclosures", {
        "owner_ref", "evidence_refs_json", "correlation_id"
    })
    for table in ("policies", "permissions", "approval_requests",
                  "approval_decisions", "governance_audit", "data_disclosures"):
        if not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
        ).fetchone():
            raise AssertionError(f"governance: missing expected table {table}")
    db.execute("BEGIN")
    db.execute(
        """INSERT INTO policies
        (policy_id,policy_name,policy_version,policy_document_json,protected,active,created_at_ms)
        VALUES (?,?,?,?,?,?,?)""",
        (bytes([8]) * 16, "rollback-probe", 1, "{}", 0, 1, 3),
    )
    db.execute(
        """INSERT INTO outbox
        (outbox_id,message_id,destination,envelope_json,state,created_at_ms)
        VALUES (?,?,?,?,?,?)""",
        (bytes([9]) * 16, bytes([10]) * 16, "event-archive", "{}", "pending", 3),
    )
    db.rollback()
    if db.execute("SELECT 1 FROM policies WHERE policy_name='rollback-probe'").fetchone():
        raise AssertionError("governance: policy survived rollback without its outbox")
    if db.execute("SELECT 1 FROM outbox WHERE message_id=?", (bytes([10]) * 16,)).fetchone():
        raise AssertionError("governance: outbox survived policy rollback")
    # Owner-scoped permission/audit projections reject new records without their
    # required owner and evidence/correlation lineage.
    policy_id = bytes([30]) * 16
    db.execute(
        """INSERT INTO policies
        (policy_id,policy_name,policy_version,policy_document_json,protected,active,created_at_ms)
        VALUES (?,?,?,?,?,?,?)""",
        (policy_id,"projection-test",1,"{}",0,1,1),
    )
    # Approval requests must be owner/session bound; a decision must match the
    # exact pending request, owner, digest and expiry, and may occur only once.
    request_id = bytes([34]) * 16
    request_fields = (
        "request_id,operation_id,requester_id,operation_digest,operation_summary,"
        "risk_class,data_categories_json,recipient_summary,policy_version_ref,"
        "requested_at_ms,expires_at_ms,state"
    )
    request_values = (
        request_id,bytes([35])*16,"owner-1","a"*64,"test approval","R1",
        "[]","test recipient","policy:projection-test:1",10,20,"pending"
    )
    expect_integrity_error(
        db, "approval request without owner/session",
        f"INSERT INTO approval_requests ({request_fields}) VALUES ({','.join('?' for _ in request_values)})",
        request_values,
    )
    db.execute(
        f"INSERT INTO approval_requests ({request_fields},owner_ref,owner_session_ref) "
        f"VALUES ({','.join('?' for _ in request_values)},?,?)",
        (*request_values,"owner-1","session-1"),
    )
    expect_integrity_error(
        db, "approval decision with mismatched digest",
        """INSERT INTO approval_decisions
        (decision_id,request_id,authenticated_owner_ref,decision,approved_digest,
         decided_at_ms,authentication_context_ref)
        VALUES (?,?,?,?,?,?,?)""",
        (bytes([36])*16,request_id,"owner-1","approved","b"*64,15,"session-1"),
    )
    db.execute(
        """INSERT INTO approval_decisions
        (decision_id,request_id,authenticated_owner_ref,decision,approved_digest,
         decided_at_ms,authentication_context_ref)
        VALUES (?,?,?,?,?,?,?)""",
        (bytes([36])*16,request_id,"owner-1","approved","a"*64,15,"session-1"),
    )
    request_state = db.execute(
        "SELECT state FROM approval_requests WHERE request_id=?", (request_id,)
    ).fetchone()[0]
    if request_state != "approved":
        raise AssertionError("governance: exact approval decision did not advance request state")
    expect_integrity_error(
        db, "second decision for one approval request",
        """INSERT INTO approval_decisions
        (decision_id,request_id,authenticated_owner_ref,decision,approved_digest,
         decided_at_ms,authentication_context_ref)
        VALUES (?,?,?,?,?,?,?)""",
        (bytes([37])*16,request_id,"owner-1","denied","a"*64,16,"session-1"),
    )
    expect_integrity_error(
        db, "permission without owner/status/policy version",
        """INSERT INTO permissions
        (permission_id,subject_id,capability_id,operation_scope_json,resource_scope_json,
         data_scope_json,side_effect_scope_json,environment_scope_json,valid_from_ms,
         grant_source,policy_id,created_at_ms,status,policy_version_ref)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (bytes([31])*16,"subject","capability","{}","{}","{}","{}","{}",1,
         "owner_grant",policy_id,2,"active","policy:projection-test:1"),
    )
    db.execute(
        """INSERT INTO permissions
        (permission_id,subject_id,capability_id,operation_scope_json,resource_scope_json,
         data_scope_json,side_effect_scope_json,environment_scope_json,valid_from_ms,
         grant_source,policy_id,created_at_ms,owner_ref,status,approval_ref,policy_version_ref)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (bytes([31])*16,"subject","capability","{}","{}","{}","{}","{}",1,
         "owner_grant",policy_id,2,"owner-1","active",None,"policy:projection-test:1"),
    )
    expect_integrity_error(
        db, "governance audit without owner/evidence/correlation",
        """INSERT INTO governance_audit
        (audit_id,actor_id,action,details_digest,occurred_at_ms,record_digest)
        VALUES (?,?,?,?,?,?)""",
        (bytes([32])*16,"owner-1","permission.grant","d"*64,3,"e"*64),
    )
    db.execute(
        """INSERT INTO governance_audit
        (audit_id,actor_id,action,details_digest,occurred_at_ms,record_digest,
         owner_ref,evidence_refs_json,correlation_id)
        VALUES (?,?,?,?,?,?,?,?,?)""",
        (bytes([32])*16,"owner-1","permission.grant","d"*64,3,"e"*64,
         "owner-1",'["evidence:grant"]',"00000000-0000-4000-8000-000000000001"),
    )
    expect_integrity_error(
        db, "data disclosure without owner/evidence/correlation",
        """INSERT INTO data_disclosures
        (disclosure_id,provider_id,purpose,data_categories_json,payload_digest,
         policy_version_ref,disclosed_at_ms,outcome)
        VALUES (?,?,?,?,?,?,?,?)""",
        (bytes([33])*16,"provider","purpose","[]","f"*64,"policy:1",4,"sent"),
    )
    db.execute(
        """INSERT INTO data_disclosures
        (disclosure_id,provider_id,purpose,data_categories_json,payload_digest,
         policy_version_ref,disclosed_at_ms,outcome,owner_ref,evidence_refs_json,correlation_id)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (bytes([33])*16,"provider","purpose","[]","f"*64,"policy:1",4,"sent",
         "owner-1",'["evidence:disclosure"]',"00000000-0000-4000-8000-000000000002"),
    )
    db.commit()
    validate_query_projection_source_columns("aurion_governance.db", db)
    check_database("governance projection smoke", db)


    require_columns(db, "dataset_source_authorizations", {
        "authorization_id", "owner_ref", "source_ref", "source_content_sha256",
        "license_or_terms_digest", "permitted_purposes_json", "training_permission", "status", "revoked_at_ms", "revocation_ref",
        "memory_retention_permission", "private_data_authorization_ref", "record_digest",
    })
    require_columns(db, "dataset_source_authorization_revocations", {
        "revocation_id", "authorization_id", "authorization_record_digest",
        "approval_request_id", "operation_id", "revocation_digest",
    })
    authorization_id = bytes([41]) * 16
    approval_request_id = bytes([42]) * 16
    operation_id = bytes([43]) * 16
    db.execute(
        """INSERT INTO approval_requests
        (request_id,operation_id,requester_id,operation_digest,operation_summary,risk_class,
         data_categories_json,policy_version_ref,requested_at_ms,expires_at_ms,state,
         owner_ref,owner_session_ref)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (approval_request_id,operation_id,"owner-dataset","a"*64,"dataset source authorization",
         "R5",'["training_data"]',"policy:v1",1,100,"pending",
         "owner-dataset","owner-session:dataset"),
    )
    db.execute(
        """INSERT INTO approval_decisions
        (decision_id,request_id,authenticated_owner_ref,decision,approved_digest,
         decided_at_ms,authentication_context_ref)
        VALUES (?,?,?,?,?,?,?)""",
        (bytes([45])*16,approval_request_id,"owner-dataset","approved","a"*64,2,
         "owner-session:dataset"),
    )
    db.execute(
        """INSERT INTO dataset_source_authorizations
        (authorization_id,authorization_revision,owner_ref,source_ref,source_content_sha256,
         source_origin_json,rights_holder_ref,authorization_basis,license_or_terms_ref,
         license_or_terms_digest,permitted_purposes_json,training_permission,
         memory_retention_permission,private_data_classification,private_data_authorization_ref,
         project_ref,model_family_ref,dataset_scope_ref,policy_version_ref,valid_from_ms,
         expires_at_ms,status,revoked_at_ms,revocation_ref,approval_request_id,decision_ref,
         supersedes_authorization_id,created_at_ms,record_digest)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (authorization_id,1,"owner-dataset","source:one","b"*64,'{"acquisition_method":"licensed_repository_export","origin_ref":"source-origin:one","acquired_at":"2026-11-16T20:00:00Z"}',
         "rights-holder:one","license","license:one","c"*64,'["foundation_pretraining"]',
         "allow","deny","public",None,"project:one","model-family","dataset:one","policy:v1",
         1,90,"active",None,None,approval_request_id,"decision:dataset-approval",None,2,"d"*64),
    )
    db.execute(
        """INSERT INTO dataset_source_authorization_revocations
        (revocation_id,authorization_id,authorization_record_digest,owner_ref,actor_identity,
         approval_request_id,operation_id,reason_ref,policy_version_ref,revoked_at_ms,revocation_digest)
        VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (bytes([44])*16,authorization_id,"d"*64,"owner-dataset","owner-session:dataset",
         approval_request_id,operation_id,"reason:withdrawn","policy:v1",3,"e"*64),
    )
    db.commit()
    expect_integrity_error(
        db, "governance immutable dataset authorization",
        "UPDATE dataset_source_authorizations SET status='denied' WHERE authorization_id=?",
        (authorization_id,),
    )
    expect_integrity_error(
        db, "governance append-only dataset revocation",
        "DELETE FROM dataset_source_authorization_revocations WHERE authorization_id=?",
        (authorization_id,),
    )
    db.commit()
    check_database("governance dataset-rights smoke", db)
    db.close()


def main() -> int:
    if sqlite3.sqlite_version_info < (3, 38, 0):
        raise AssertionError(
            f"SQLite {sqlite3.sqlite_version} is below proposed minimum 3.38.0"
        )
    test_memory()
    test_events()
    test_governance()
    print(
        f"PASS: all three SQLite stores and twenty-two ordered DDL files executed; "
        f"SQLite {sqlite3.sqlite_version}; FK/integrity checks passed; "
        "memory v4 interaction/objective, v8 model-lineage/pointer, v9 dataset-rights, "
        "v10 selective-sync and v11 capability-catalog invariants; "
        "event v3/v4/v5/v6 saga/outbox invariants; and governance v2/v3/v4/v5 approval, source-authorization and append-only revocation invariants passed."
    )
    print(
        "LIMIT: host smoke validation only; Android/Termux baseline, crash/restore, "
        "concurrency, cross-store recovery and runtime handlers remain unverified."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)
