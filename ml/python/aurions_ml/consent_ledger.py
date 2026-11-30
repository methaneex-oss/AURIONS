"""Explicit, revocable consent ledger for scoped personal-context use.

This ledger is a gate: callers must check it before ingest/retrieval. It does
not itself erase content from other stores; erasure is a separate operation.
"""
from __future__ import annotations

import sqlite3
import threading
import time
from contextlib import contextmanager
import uuid
from pathlib import Path

_ALLOWED_PURPOSES = {"memory_capture", "memory_retrieval", "personalization"}


class ConsentLedger:
    def __init__(self, database: str | Path):
        self._db = sqlite3.connect(str(database), timeout=10, isolation_level=None, check_same_thread=False)
        self._lock = threading.RLock()
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.execute("PRAGMA busy_timeout=10000")
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS context_consent (
                consent_id TEXT PRIMARY KEY,
                subject_ref TEXT NOT NULL,
                scope_ref TEXT NOT NULL,
                purpose TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('granted','revoked')),
                revision INTEGER NOT NULL CHECK(revision > 0),
                created_at_ms INTEGER NOT NULL,
                updated_at_ms INTEGER NOT NULL,
                UNIQUE(subject_ref, scope_ref, purpose)
            );
            CREATE TABLE IF NOT EXISTS consent_audit (
                event_id TEXT PRIMARY KEY,
                consent_id TEXT NOT NULL REFERENCES context_consent(consent_id),
                event TEXT NOT NULL CHECK(event IN ('grant','revoke')),
                revision INTEGER NOT NULL,
                actor_ref TEXT NOT NULL,
                occurred_at_ms INTEGER NOT NULL
            );
        """)

    def close(self) -> None:
        self._db.close()

    @staticmethod
    def _validate(subject: str, scope: str, purpose: str, actor: str) -> None:
        if not all(isinstance(v, str) and v.strip() for v in (subject, scope, actor)):
            raise ValueError("subject, scope and actor refs must be non-empty")
        if purpose not in _ALLOWED_PURPOSES:
            raise ValueError("purpose is not an allowed personal-context operation")

    def grant(self, subject_ref: str, scope_ref: str, purpose: str, actor_ref: str) -> int:
        with self._lock:
            self._validate(subject_ref, scope_ref, purpose, actor_ref)
            now = int(time.time() * 1000)
            self._db.execute("BEGIN IMMEDIATE")
            try:
                row = self._db.execute(
                    "SELECT consent_id,revision FROM context_consent WHERE subject_ref=? AND scope_ref=? AND purpose=?",
                    (subject_ref, scope_ref, purpose)).fetchone()
                if row:
                    cid, revision = row["consent_id"], row["revision"] + 1
                    self._db.execute("UPDATE context_consent SET status='granted',revision=?,updated_at_ms=? WHERE consent_id=?",
                                     (revision, now, cid))
                else:
                    cid, revision = str(uuid.uuid4()), 1
                    self._db.execute("INSERT INTO context_consent VALUES(?,?,?,?,?,?,?,?)",
                                     (cid, subject_ref, scope_ref, purpose, "granted", revision, now, now))
                self._db.execute("INSERT INTO consent_audit VALUES(?,?,?,?,?,?)",
                                 (str(uuid.uuid4()), cid, "grant", revision, actor_ref, now))
                self._db.execute("COMMIT")
                return revision
            except Exception:
                self._db.execute("ROLLBACK")
                raise

    def revoke(self, subject_ref: str, scope_ref: str, purpose: str, actor_ref: str) -> int:
        with self._lock:
            self._validate(subject_ref, scope_ref, purpose, actor_ref)
            now = int(time.time() * 1000)
            self._db.execute("BEGIN IMMEDIATE")
            try:
                row = self._db.execute(
                    "SELECT consent_id,revision,status FROM context_consent WHERE subject_ref=? AND scope_ref=? AND purpose=?",
                    (subject_ref, scope_ref, purpose)).fetchone()
                if row is None:
                    self._db.execute("COMMIT")
                    return 0
                if row["status"] == "revoked":
                    self._db.execute("COMMIT")
                    return row["revision"]
                revision = row["revision"] + 1
                self._db.execute("UPDATE context_consent SET status='revoked',revision=?,updated_at_ms=? WHERE consent_id=?",
                                 (revision, now, row["consent_id"]))
                self._db.execute("INSERT INTO consent_audit VALUES(?,?,?,?,?,?)",
                                 (str(uuid.uuid4()), row["consent_id"], "revoke", revision, actor_ref, now))
                self._db.execute("COMMIT")
                return revision
            except Exception:
                self._db.execute("ROLLBACK")
                raise

        @contextmanager
    def operation_guard(self, subject_ref: str, scope_ref: str, purpose: str):
        """Serialize consent decision and gated operation against revocation.

        The SQLite write lock is held for the duration of the caller's store
        operation. A concurrent revoke therefore linearizes before or after
        this operation, rather than between authorization and use.
        """
        if purpose not in _ALLOWED_PURPOSES:
            yield False
            return
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                row = self._db.execute(
                    "SELECT status FROM context_consent WHERE subject_ref=? AND scope_ref=? AND purpose=?",
                    (subject_ref, scope_ref, purpose)).fetchone()
                permitted = bool(row and row["status"] == "granted")
                yield permitted
                self._db.execute("COMMIT")
            except Exception:
                if self._db.in_transaction:
                    self._db.execute("ROLLBACK")
                raise

    def allowed(self, subject_ref: str, scope_ref: str, purpose: str) -> bool:
        with self._lock:
            if purpose not in _ALLOWED_PURPOSES:
                return False
            row = self._db.execute("SELECT status FROM context_consent WHERE subject_ref=? AND scope_ref=? AND purpose=?",
                                   (subject_ref, scope_ref, purpose)).fetchone()
            return bool(row and row["status"] == "granted")

    def audit(self, subject_ref: str, scope_ref: str, purpose: str) -> list[dict]:
        with self._lock:
            row = self._db.execute("SELECT consent_id FROM context_consent WHERE subject_ref=? AND scope_ref=? AND purpose=?",
                                   (subject_ref, scope_ref, purpose)).fetchone()
            if not row:
                return []
            return [dict(r) for r in self._db.execute(
                "SELECT event,revision,actor_ref,occurred_at_ms FROM consent_audit WHERE consent_id=? ORDER BY revision",
                (row["consent_id"],))]


class PersonalContextGate:
    """Consent-enforcing adapter with subject/scope-isolated provenance."""
    _PREFIX = "aurions-personal-context:"
    _SEPARATOR = ":"

    def __init__(self, ledger: ConsentLedger, experience_store):
        self._ledger = ledger
        self._store = experience_store

    @classmethod
    def _scope_prefix(cls, subject_ref: str, scope_ref: str) -> str:
        import hashlib
        token = hashlib.sha256((subject_ref + "\0" + scope_ref).encode("utf-8")).hexdigest()
        return cls._PREFIX + token + cls._SEPARATOR

    def record(self, subject_ref: str, scope_ref: str, content: str, provenance_ref: str, sensitivity: int = 0):
        if not isinstance(content, str) or not content.strip():
            raise ValueError("personal-context content must be non-empty")
        if not isinstance(provenance_ref, str) or not provenance_ref.strip():
            raise ValueError("provenance reference must be non-empty")
        if not isinstance(sensitivity, int) or isinstance(sensitivity, bool) or sensitivity < 0:
            raise ValueError("sensitivity must be a non-negative integer")
        scoped_ref = self._scope_prefix(subject_ref, scope_ref) + provenance_ref
        with self._ledger.operation_guard(subject_ref, scope_ref, "memory_capture") as permitted:
            if not permitted:
                raise PermissionError("memory capture consent is absent or revoked")
            return self._store.record("personal_context", content, scoped_ref, sensitivity)

    def search(self, subject_ref: str, scope_ref: str, query: str, limit: int = 10):
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be non-empty")
        if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        prefix = self._scope_prefix(subject_ref, scope_ref)
        scope_token = prefix.split(self._SEPARATOR)[1][:24]
        # Retrieve candidates using the unique scope token, not the user's
        # broad query. This prevents unrelated scopes from exhausting the
        # store's candidate budget before scope filtering. The underlying
        # store is still bounded (at most 100 returned candidates).
        query_terms = [term.casefold() for term in query.split() if len(term) >= 2]
        with self._ledger.operation_guard(subject_ref, scope_ref, "memory_retrieval") as permitted:
            if not permitted:
                raise PermissionError("memory retrieval consent is absent or revoked")
            candidates = self._store.search(scope_token, 100)
            scoped = [match for match in candidates
                      if getattr(getattr(match, "experience", None), "provenance_ref", "").startswith(prefix)]
            if not query_terms:
                return scoped[:limit]
            relevant = [match for match in scoped
                        if any(term in getattr(getattr(match, "experience", None), "content", "").casefold()
                               for term in query_terms)]
            return relevant[:limit]
