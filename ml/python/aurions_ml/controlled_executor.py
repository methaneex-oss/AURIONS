"""Fail-closed local action protocol. Only explicitly allowlisted append-note is executable.

This is not a shell, device-control, or network executor. It requires caller
authorization and confines writes to a configured root directory.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

_ACTION = "append_note"
_MAX_ACTION_BYTES = 64 * 1024
_MAX_TARGET_BYTES = 1024 * 1024


class ActionDenied(PermissionError):
    pass


class ControlledExecutor:
    def __init__(self, workspace: str | Path, audit_db: str | Path, allowed_actions=()):
        self._root = Path(workspace).resolve()
        self._root.mkdir(parents=True, exist_ok=True)
        self._allowed = frozenset(allowed_actions)
        self._db = sqlite3.connect(str(audit_db), timeout=10, isolation_level=None, check_same_thread=False)
        self._lock = threading.RLock()
        self._db.execute("PRAGMA busy_timeout=10000")
        self._db.execute("""
            CREATE TABLE IF NOT EXISTS execution_audit(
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

    def close(self):
        with self._lock:
            self._db.close()

    def execute(self, action: str, *, target: str, text: str, idempotency_key: str,
                authorized: bool, dry_run: bool = True) -> dict[str, Any]:
        import hashlib
        import time

        if not all(isinstance(x, str) and x.strip() for x in (action, target, text, idempotency_key)):
            raise ValueError("action, target, text, and idempotency key must be non-empty strings")
        if not isinstance(authorized, bool) or not isinstance(dry_run, bool):
            raise ValueError("authorized and dry_run must be booleans")
        if len(text.encode("utf-8")) > _MAX_ACTION_BYTES:
            raise ValueError("payload exceeds 64 KiB action limit")
        digest = hashlib.sha256((action + "\\0" + target + "\\0" + text + "\\0" + str(dry_run)).encode()).hexdigest()

        # Serialize idempotency check, side effect and audit insertion across
        # independent executor instances/processes using SQLite's write lock.
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                prior = self._db.execute("SELECT request_digest,result_json FROM execution_audit WHERE idempotency_key=?",
                                         (idempotency_key,)).fetchone()
                if prior:
                    if prior[0] != digest:
                        raise ValueError("idempotency key was reused for a different request")
                    self._db.execute("COMMIT")
                    return json.loads(prior[1])

                status, result = "denied", {"ok": False, "reason": "authorization or policy denied"}
                try:
                    if action != _ACTION or not authorized or action not in self._allowed:
                        raise ActionDenied("action is unregistered, unauthorized, or not allowlisted")
                    rel = Path(target)
                    if rel.is_absolute() or any(part in ("..", "") for part in rel.parts):
                        raise ActionDenied("target must be a safe relative path")
                    lexical = self._root / rel
                    cursor = self._root
                    for part in rel.parts:
                        cursor = cursor / part
                        if cursor.is_symlink():
                            raise ActionDenied("symlink components are not allowed")
                    parent = lexical.parent
                    if not dry_run:
                        parent.mkdir(parents=True, exist_ok=True)
                    destination = lexical.resolve()
                    if destination == self._root or self._root not in destination.parents:
                        raise ActionDenied("target escapes workspace")
                    if destination.exists() and not destination.is_file():
                        raise ActionDenied("target must be a regular file")
                    old_size = destination.stat().st_size if destination.exists() else 0
                    payload = (text + "\\n").encode("utf-8")
                    if old_size + len(payload) > _MAX_TARGET_BYTES:
                        raise ValueError("target exceeds 1 MiB file limit")
                    if dry_run:
                        status, result = "dry_run", {"ok": True, "action": action, "target": rel.as_posix(), "bytes": len(payload)}
                    else:
                        with destination.open("ab") as stream:
                            stream.write(payload)
                            stream.flush()
                        status, result = "completed", {"ok": True, "action": action, "target": rel.as_posix(), "bytes": len(payload)}
                except ActionDenied as exc:
                    status, result = "denied", {"ok": False, "reason": str(exc)}
                except Exception as exc:
                    status, result = "failed", {"ok": False, "reason": type(exc).__name__}

                self._db.execute("INSERT INTO execution_audit(idempotency_key,action,target_ref,request_digest,status,result_json,created_at_ms) VALUES(?,?,?,?,?,?,?)",
                                 (idempotency_key, action, target, digest, status, json.dumps(result, sort_keys=True), int(time.time()*1000)))
                self._db.execute("COMMIT")
                return result
            except Exception:
                if self._db.in_transaction:
                    self._db.execute("ROLLBACK")
                raise

    def audit(self, idempotency_key: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._db.execute("SELECT action,target_ref,status,result_json,created_at_ms FROM execution_audit WHERE idempotency_key=?",
                                   (idempotency_key,)).fetchone()
            if row is None:
                return None
            return {"action": row[0], "target": row[1], "status": row[2],
                    "result": json.loads(row[3]), "created_at_ms": row[4]}
