import pytest
from aurions_ml.controlled_executor import ControlledExecutor

def test_executor_requires_explicit_permission_and_dry_run_by_default(tmp_path):
    e = ControlledExecutor(tmp_path / "workspace", tmp_path / "audit.db", allowed_actions=("append_note",))
    denied = e.execute("append_note", target="notes.txt", text="hello", idempotency_key="denied-1", authorized=False)
    assert denied["ok"] is False
    preview = e.execute("append_note", target="notes.txt", text="hello", idempotency_key="preview-1", authorized=True)
    assert preview["ok"] and preview["bytes"] == 6
    assert not (tmp_path / "workspace" / "notes.txt").exists()
    nested_preview = e.execute("append_note", target="nested/preview.txt", text="preview", idempotency_key="nested-preview", authorized=True)
    assert nested_preview["ok"] and not (tmp_path / "workspace" / "nested").exists()
    assert e.audit("preview-1")["status"] == "dry_run"
    e.close()

def test_executor_executes_allowlisted_action_and_idempotency(tmp_path):
    e = ControlledExecutor(tmp_path / "workspace", tmp_path / "audit.db", allowed_actions=("append_note",))
    args = dict(action="append_note", target="notes/today.txt", text="safe", idempotency_key="once", authorized=True, dry_run=False)
    first = e.execute(**args)
    second = e.execute(**args)
    assert first == second and first["ok"]
    assert (tmp_path / "workspace" / "notes" / "today.txt").read_text() == "safe\n"
    assert e.audit("once")["status"] == "completed"
    with pytest.raises(ValueError):
        e.execute(**{**args, "text":"changed"})
    e.close()

def test_executor_denies_unknown_actions_path_escape_and_symlink(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("keep")
    inside = root / "inside.txt"
    inside.write_text("internal")
    (root / "link").symlink_to(outside)
    (root / "inlink").symlink_to(inside)
    e = ControlledExecutor(root, tmp_path / "audit.db", allowed_actions=("append_note",))
    unknown = e.execute("shell", target="x", text="cmd", idempotency_key="unknown", authorized=True)
    assert not unknown["ok"] and e.audit("unknown")["status"] == "denied"
    escape = e.execute("append_note", target="../outside.txt", text="bad", idempotency_key="escape", authorized=True)
    assert not escape["ok"]
    link = e.execute("append_note", target="link", text="bad", idempotency_key="link", authorized=True)
    inlink = e.execute("append_note", target="inlink", text="bad", idempotency_key="inlink", authorized=True)
    assert not link["ok"] and not inlink["ok"]
    assert outside.read_text() == "keep" and inside.read_text() == "internal"
    e.close()

def test_executor_payload_and_file_size_limits(tmp_path):
    e = ControlledExecutor(tmp_path / "workspace", tmp_path / "audit.db", allowed_actions=("append_note",))
    with pytest.raises(ValueError):
        e.execute("append_note", target="a", text="x" * (64 * 1024 + 1), idempotency_key="big", authorized=True)
    target = tmp_path / "workspace" / "large.txt"
    target.write_bytes(b"x" * (1024 * 1024))
    result = e.execute("append_note", target="large.txt", text="a", idempotency_key="full", authorized=True, dry_run=False)
    assert not result["ok"]
    assert target.stat().st_size == 1024 * 1024
    e.close()



def test_idempotency_is_serialized_between_executor_instances(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    workspace, audit = tmp_path / "workspace", tmp_path / "audit.db"
    first = ControlledExecutor(workspace, audit, allowed_actions=("append_note",))
    second = ControlledExecutor(workspace, audit, allowed_actions=("append_note",))
    args = dict(action="append_note", target="once.txt", text="once", idempotency_key="same-key", authorized=True, dry_run=False)
    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda e: e.execute(**args), (first, second)))
    assert outcomes[0] == outcomes[1]
    assert (workspace / "once.txt").read_text() == "once\n"
    first.close(); second.close()


def test_filesystem_effect_has_durable_intent_if_audit_finalize_fails(tmp_path):
    import sqlite3

    workspace, audit = tmp_path / "workspace", tmp_path / "audit.db"
    e = ControlledExecutor(workspace, audit, allowed_actions=("append_note",))
    e._db.execute("""
        CREATE TRIGGER reject_completion BEFORE UPDATE OF status ON execution_audit
        WHEN NEW.status='completed'
        BEGIN SELECT RAISE(ABORT, 'injected audit finalization failure'); END
    """)
    args = dict(action="append_note", target="crash.txt", text="written", idempotency_key="crash-key",
                authorized=True, dry_run=False)
    with pytest.raises(sqlite3.IntegrityError):
        e.execute(**args)
    assert (workspace / "crash.txt").read_text() == "written\n"
    audit_record = e.audit("crash-key")
    assert audit_record["status"] == "pending"
    assert audit_record["result"]["reason"].startswith("side effect started")
    # Idempotent retry returns the durable pending record and does not append twice.
    retry = e.execute(**args)
    assert retry == audit_record["result"]
    assert (workspace / "crash.txt").read_text() == "written\n"
    e.close()


def test_audit_schema_migrates_existing_rows_to_pending_capability(tmp_path):
    import sqlite3

    audit = tmp_path / "legacy-audit.db"
    db = sqlite3.connect(audit)
    db.execute("""
        CREATE TABLE execution_audit(
            event_id INTEGER PRIMARY KEY AUTOINCREMENT,
            idempotency_key TEXT NOT NULL UNIQUE,
            action TEXT NOT NULL,
            target_ref TEXT NOT NULL,
            request_digest TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('dry_run','completed','denied','failed')),
            result_json TEXT NOT NULL,
            created_at_ms INTEGER NOT NULL
        )
    """)
    db.execute("INSERT INTO execution_audit VALUES(1,'old-key','append_note','old.txt','digest','completed','{}',1)")
    db.commit()
    db.close()

    executor = ControlledExecutor(tmp_path / "workspace", audit, allowed_actions=("append_note",))
    assert executor.audit("old-key")["status"] == "completed"
    executor._db.execute("INSERT INTO execution_audit(idempotency_key,action,target_ref,request_digest,status,result_json,created_at_ms) VALUES(?,?,?,?,?,?,?)",
                         ("pending-key", "append_note", "new.txt", "d", "pending", '{"ok":false}', 2))
    assert executor.audit("pending-key")["status"] == "pending"
    executor.close()
