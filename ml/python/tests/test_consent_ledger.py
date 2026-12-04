from dataclasses import dataclass
import pytest
from aurions_ml.consent_ledger import ConsentLedger, PersonalContextGate


def test_consent_is_explicit_scoped_revocable_and_audited(tmp_path):
    ledger = ConsentLedger(tmp_path / "consent.sqlite")
    assert not ledger.allowed("u", "notes", "memory_capture")
    assert ledger.grant("u", "notes", "memory_capture", "u") == 1
    assert ledger.allowed("u", "notes", "memory_capture")
    assert not ledger.allowed("u", "notes", "memory_retrieval")
    assert not ledger.allowed("u", "other", "memory_capture")
    assert ledger.revoke("u", "notes", "memory_capture", "u") == 2
    assert not ledger.allowed("u", "notes", "memory_capture")
    assert ledger.revoke("u", "notes", "memory_capture", "u") == 2
    assert [e["event"] for e in ledger.audit("u", "notes", "memory_capture")] == ["grant", "revoke"]
    ledger.close()


def test_regrant_revision_and_invalid_purpose_fail_closed(tmp_path):
    ledger = ConsentLedger(tmp_path / "consent.sqlite")
    assert ledger.grant("u", "s", "personalization", "u") == 1
    assert ledger.revoke("u", "s", "personalization", "u") == 2
    assert ledger.grant("u", "s", "personalization", "u") == 3
    assert ledger.allowed("u", "s", "personalization")
    assert not ledger.allowed("u", "s", "invalid")
    with pytest.raises(ValueError):
        ledger.grant("u", "s", "invalid", "u")
    ledger.close()


@dataclass
class Match:
    experience: object


class FakeStore:
    def __init__(self):
        self.items = []
    def record(self, source, content, provenance, sensitivity):
        self.items.append(Match(type("Experience", (), {"content":content,"provenance_ref":provenance})()))
        return self.items[-1]
    def search(self, query, limit):
        return self.items[:limit]


def test_adapter_denies_unconsented_and_isolates_scope(tmp_path):
    ledger = ConsentLedger(tmp_path / "ledger.sqlite")
    store = FakeStore()
    gate = PersonalContextGate(ledger, store)
    with pytest.raises(PermissionError):
        gate.record("u", "alpha", "secret A", "src")
    ledger.grant("u", "alpha", "memory_capture", "u")
    ledger.grant("u", "alpha", "memory_retrieval", "u")
    ledger.grant("u", "beta", "memory_capture", "u")
    gate.record("u", "alpha", "alpha memory", "source")
    gate.record("u", "beta", "beta memory", "source")
    assert [m.experience.content for m in gate.search("u", "alpha", "memory")] == ["alpha memory"]
    ledger.revoke("u", "alpha", "memory_retrieval", "u")
    with pytest.raises(PermissionError):
        gate.search("u", "alpha", "memory")
    ledger.close()
