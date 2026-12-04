"""Explicit, revocable consent ledger for scoped personal-context use.

This ledger gates capture and retrieval. Content erasure is not implemented by
this component; revocation blocks future operations but does not erase records.
"""
from __future__ import annotations
import sqlite3
import time
import uuid
from pathlib import Path

_ALLOWED_PURPOSES = {"memory_capture", "memory_retrieval", "personalization"}


class ConsentLedger:
    def __init__(self, database: str | Path):
        self._db = sqlite3.connect(str(database), timeout=10, isolation_level=None)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.execute("PRAGMA busy_timeout=10000")
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS context_consent (
                consent_id TEXT PRIMARY KEY, subject_ref TEXT NOT NULL,
                scope_ref TEXT NOT NULL, purpose TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('granted','revoked')),
                revision INTEGER NOT NULL CHECK(revision > 0),
                created_at_ms INTEGER NOT NULL, updated_at_ms INTEGER NOT NULL,
                UNIQUE(subject_ref, scope_ref, purpose)
            );
            CREATE TABLE IF NOT EXISTS consent_audit (
                event_id TEXT PRIMARY KEY,
                consent_id TEXT NOT NULL REFERENCES context_consent(consent_id),
                event TEXT NOT NULL CHECK(event IN ('grant','revoke')),
                revision INTEGER NOT NULL, actor_ref TEXT NOT NULL,
                occurred_at_ms INTEGER NOT NULL
            );
        """)

    def close(self):
        self._db.close()

    @staticmethod
    def _validate(subject, scope, purpose, actor):
        if not all(isinstance(v, str) and v.strip() for v in (subject, scope, actor)):
            raise ValueError("subject, scope and actor refs must be non-empty")
        if purpose not in _ALLOWED_PURPOSES:
            raise ValueError("unsupported consent purpose")

    def grant(self, subject_ref, scope_ref, purpose, actor_ref):
        self._validate(subject_ref, scope_ref, purpose, actor_ref)
        now = int(time.time() * 1000)
        self._db.execute("BEGIN IMMEDIATE")
        try:
            row = self._db.execute("SELECT consent_id,revision FROM context_consent WHERE subject_ref=? AND scope_ref=? AND purpose=?",
                                   (subject_ref, scope_ref, purpose)).fetchone()
            if row:
                cid, rev = row["consent_id"], row["revision"] + 1
                self._db.execute("UPDATE context_consent SET status='granted',revision=?,updated_at_ms=? WHERE consent_id=?", (rev,now,cid))
            else:
                cid, rev = str(uuid.uuid4()), 1
                self._db.execute("INSERT INTO context_consent VALUES(?,?,?,?,?,?,?,?)", (cid,subject_ref,scope_ref,purpose,"granted",rev,now,now))
            self._db.execute("INSERT INTO consent_audit VALUES(?,?,?,?,?,?)", (str(uuid.uuid4()),cid,"grant",rev,actor_ref,now))
            self._db.execute("COMMIT")
            return rev
        except Exception:
            self._db.execute("ROLLBACK")
            raise

    def revoke(self, subject_ref, scope_ref, purpose, actor_ref):
        self._validate(subject_ref, scope_ref, purpose, actor_ref)
        now = int(time.time() * 1000)
        self._db.execute("BEGIN IMMEDIATE")
        try:
            row = self._db.execute("SELECT consent_id,revision,status FROM context_consent WHERE subject_ref=? AND scope_ref=? AND purpose=?",
                                   (subject_ref,scope_ref,purpose)).fetchone()
            if row is None or row["status"] == "revoked":
                self._db.execute("COMMIT")
                return 0 if row is None else row["revision"]
            rev = row["revision"] + 1
            self._db.execute("UPDATE context_consent SET status='revoked',revision=?,updated_at_ms=? WHERE consent_id=?", (rev,now,row["consent_id"]))
            self._db.execute("INSERT INTO consent_audit VALUES(?,?,?,?,?,?)", (str(uuid.uuid4()),row["consent_id"],"revoke",rev,actor_ref,now))
            self._db.execute("COMMIT")
            return rev
        except Exception:
            self._db.execute("ROLLBACK")
            raise

    def allowed(self, subject_ref, scope_ref, purpose):
        if purpose not in _ALLOWED_PURPOSES:
            return False
        row = self._db.execute("SELECT status FROM context_consent WHERE subject_ref=? AND scope_ref=? AND purpose=?",
                               (subject_ref,scope_ref,purpose)).fetchone()
        return bool(row and row["status"] == "granted")

    def audit(self, subject_ref, scope_ref, purpose):
        row = self._db.execute("SELECT consent_id FROM context_consent WHERE subject_ref=? AND scope_ref=? AND purpose=?",
                               (subject_ref,scope_ref,purpose)).fetchone()
        if not row:
            return []
        return [dict(r) for r in self._db.execute("SELECT event,revision,actor_ref,occurred_at_ms FROM consent_audit WHERE consent_id=? ORDER BY revision",
                                                  (row["consent_id"],))]


class PersonalContextGate:
    """Consent-enforcing adapter with scope-filtered retrieval."""
    _SEPARATOR = "::aurions-scope::"

    def __init__(self, ledger: ConsentLedger, experience_store):
        self._ledger, self._store = ledger, experience_store

    def record(self, subject_ref, scope_ref, content, provenance_ref, sensitivity=0):
        if not self._ledger.allowed(subject_ref, scope_ref, "memory_capture"):
            raise PermissionError("memory capture consent absent or revoked")
        scoped_provenance = scope_ref + self._SEPARATOR + provenance_ref
        return self._store.record("personal_context", content, scoped_provenance, sensitivity)

    def search(self, subject_ref, scope_ref, query, limit=10):
        if not self._ledger.allowed(subject_ref, scope_ref, "memory_retrieval"):
            raise PermissionError("memory retrieval consent absent or revoked")
        matches = self._store.search(query, limit * 10)
        prefix = scope_ref + self._SEPARATOR
        return [m for m in matches if m.experience.provenance_ref.startswith(prefix)][:limit]
