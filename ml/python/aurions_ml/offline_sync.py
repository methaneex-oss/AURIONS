"""Minimal offline-first signed event exchange for simulated peers.

The caller supplies a shared HMAC key. This is a bounded demo protocol, not
production key management, transport, or multi-device synchronization.
"""
from __future__ import annotations
import hashlib
import hmac
import json
import sqlite3
import threading
import time
import uuid
from typing import Any

PROTOCOL_VERSION = 1
MAX_EVENT_BYTES = 64 * 1024


class SyncProtocolError(ValueError):
    pass


def _canonical(obj: dict[str, Any]) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


class OfflineSyncLedger:
    def __init__(self, node_id: str, database: str, shared_key: bytes):
        if not node_id or not isinstance(shared_key, bytes) or len(shared_key) < 32:
            raise ValueError("node ID and >=32-byte HMAC key are required")
        self.node_id, self._key = node_id, shared_key
        self._db = sqlite3.connect(database, timeout=10, isolation_level=None, check_same_thread=False)
        self._lock = threading.RLock()
        self._db.execute("PRAGMA busy_timeout=10000")
        self._db.executescript("""
          CREATE TABLE IF NOT EXISTS sync_events(
            event_id TEXT PRIMARY KEY, origin_node TEXT NOT NULL, sequence INTEGER NOT NULL,
            event_type TEXT NOT NULL, payload_json TEXT NOT NULL, digest TEXT NOT NULL,
            signature TEXT NOT NULL, received_at_ms INTEGER NOT NULL,
            UNIQUE(origin_node, sequence));
          CREATE TABLE IF NOT EXISTS sync_outbox(
            event_id TEXT PRIMARY KEY REFERENCES sync_events(event_id), delivered INTEGER NOT NULL DEFAULT 0);
          CREATE TABLE IF NOT EXISTS sync_sequence(node_id TEXT PRIMARY KEY, last_sequence INTEGER NOT NULL);
        """)

    def close(self):
        self._db.close()

    def publish(self, event_type: str, payload: dict[str, Any]) -> dict[str, Any]:
        if not event_type or not isinstance(payload, dict):
            raise ValueError("event type and object payload required")
        body = {"version": PROTOCOL_VERSION, "event_id": str(uuid.uuid4()),
                "origin_node": self.node_id, "event_type": event_type,
                "payload": payload, "created_at_ms": int(time.time()*1000)}
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
                try:
                    # Allocate the sequence while holding SQLite's writer lock. This
                # prevents concurrent publishers from observing the same sequence.
                row = self._db.execute("SELECT last_sequence FROM sync_sequence WHERE node_id=?", (self.node_id,)).fetchone()
                sequence = (row[0] if row else 0) + 1
                body["sequence"] = sequence
                if len(_canonical(body)) > MAX_EVENT_BYTES:
                    raise ValueError("event exceeds size limit")
                digest = hashlib.sha256(_canonical(body)).hexdigest()
                signature = hmac.new(self._key, digest.encode(), hashlib.sha256).hexdigest()
                self._db.execute("INSERT INTO sync_sequence VALUES(?,?) ON CONFLICT(node_id) DO UPDATE SET last_sequence=excluded.last_sequence", (self.node_id, sequence))
                self._db.execute("INSERT INTO sync_events VALUES(?,?,?,?,?,?,?,?)", (body["event_id"],self.node_id,sequence,event_type,json.dumps(payload,sort_keys=True),digest,signature,body["created_at_ms"]))
                self._db.execute("INSERT INTO sync_outbox(event_id) VALUES(?)", (body["event_id"],))
                self._db.execute("COMMIT")
            except Exception:
                if self._db.in_transaction:
                    self._db.execute("ROLLBACK")
                raise
            return {**body, "digest":digest, "signature":signature}

    def pending(self) -> list[dict[str, Any]]:
        rows = self._db.execute("""SELECT e.event_id,e.origin_node,e.sequence,e.event_type,e.payload_json,e.digest,e.signature,e.received_at_ms
                                  FROM sync_events e JOIN sync_outbox o USING(event_id) WHERE o.delivered=0 ORDER BY e.sequence""").fetchall()
        return [{"version":PROTOCOL_VERSION,"event_id":r[0],"origin_node":r[1],"sequence":r[2],
                 "event_type":r[3],"payload":json.loads(r[4]),"created_at_ms":r[7],
                 "digest":r[5],"signature":r[6]} for r in rows]

    def mark_delivered(self, event_id: str) -> None:
        self._db.execute("UPDATE sync_outbox SET delivered=1 WHERE event_id=?", (event_id,))

    def ingest(self, message: dict[str, Any]) -> str:
        required = {"version","event_id","origin_node","sequence","event_type","payload","created_at_ms","digest","signature"}
        if not isinstance(message, dict) or set(message) != required:
            raise SyncProtocolError("invalid envelope fields")
        if message["version"] != PROTOCOL_VERSION:
            raise SyncProtocolError("unsupported protocol version")
        if message["origin_node"] == self.node_id:
            raise SyncProtocolError("self-originated envelope rejected")
        if not isinstance(message["sequence"], int) or message["sequence"] < 1:
            raise SyncProtocolError("invalid sequence")
        if not isinstance(message["payload"], dict) or not message["event_type"]:
            raise SyncProtocolError("invalid event payload/type")
        body = {k:message[k] for k in ("version","event_id","origin_node","event_type","payload","created_at_ms","sequence")}
        if len(_canonical(body)) > MAX_EVENT_BYTES:
            raise SyncProtocolError("envelope exceeds size limit")
        digest = hashlib.sha256(_canonical(body)).hexdigest()
        if not hmac.compare_digest(digest, str(message["digest"])):
            raise SyncProtocolError("digest mismatch")
        expected = hmac.new(self._key,digest.encode(),hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected,str(message["signature"])):
            raise SyncProtocolError("signature mismatch")
        # Duplicate/collision checks and insertion must be one transaction so
        # concurrent ingest calls cannot race between the checks and insert.
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
                try:
                    prior = self._db.execute("SELECT digest FROM sync_events WHERE event_id=?", (message["event_id"],)).fetchone()
                if prior:
                    if prior[0] != digest:
                        raise SyncProtocolError("event ID collision")
                    self._db.execute("COMMIT")
                    return "duplicate"
                seq_prior = self._db.execute("SELECT event_id,digest FROM sync_events WHERE origin_node=? AND sequence=?", (message["origin_node"],message["sequence"])).fetchone()
                if seq_prior:
                    if seq_prior[1] != digest:
                        raise SyncProtocolError("origin sequence collision")
                    self._db.execute("COMMIT")
                    return "duplicate"
                self._db.execute("INSERT INTO sync_events VALUES(?,?,?,?,?,?,?,?)", (message["event_id"],message["origin_node"],message["sequence"],message["event_type"],json.dumps(message["payload"],sort_keys=True),digest,message["signature"],message["created_at_ms"]))
                self._db.execute("COMMIT")
                return "accepted"
            except Exception:
                if self._db.in_transaction:
                    self._db.execute("ROLLBACK")
                raise

    def events(self, origin_node: str | None = None) -> list[dict[str, Any]]:
        query = "SELECT event_id,origin_node,sequence,event_type,payload_json,digest FROM sync_events"
        rows = self._db.execute(query + " ORDER BY origin_node,sequence").fetchall()
        return [dict(event_id=r[0],origin_node=r[1],sequence=r[2],event_type=r[3],payload=json.loads(r[4]),digest=r[5])
                for r in rows if origin_node is None or r[1] == origin_node]
