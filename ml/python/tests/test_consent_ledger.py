import pytest
from aurions_ml.consent_ledger import ConsentLedger, PersonalContextGate


def test_consent_is_explicit_scoped_and_revocable(tmp_path):
    ledger = ConsentLedger(tmp_path / "consent.sqlite")
    assert not ledger.allowed("user:1", "scope:notes", "memory_capture")
    assert ledger.grant("user:1", "scope:notes", "memory_capture", "actor:user") == 1
    assert ledger.allowed("user:1", "scope:notes", "memory_capture")
    assert not ledger.allowed("user:1", "scope:notes", "memory_retrieval")
    assert not ledger.allowed("user:1", "scope:other", "memory_capture")
    assert ledger.revoke("user:1", "scope:notes", "memory_capture", "actor:user") == 2
    assert not ledger.allowed("user:1", "scope:notes", "memory_capture")
    assert ledger.revoke("user:1", "scope:notes", "memory_capture", "actor:user") == 2
    assert [x["event"] for x in ledger.audit("user:1", "scope:notes", "memory_capture")] == ["grant", "revoke"]
    ledger.close()


def test_regrant_revisions_and_unknown_purpose_fails_closed(tmp_path):
    ledger = ConsentLedger(tmp_path / "consent.sqlite")
    assert ledger.grant("u", "s", "personalization", "u") == 1
    assert ledger.revoke("u", "s", "personalization", "u") == 2
    assert ledger.grant("u", "s", "personalization", "u") == 3
    assert ledger.allowed("u", "s", "personalization")
    assert not ledger.allowed("u", "s", "unknown")
    try:
        ledger.grant("u", "s", "unknown", "u")
    except ValueError:
        pass
    else:
        raise AssertionError("unsupported purpose accepted")
    ledger.close()


def test_gate_rejects_bad_inputs_and_bounds_search(tmp_path):
    ledger = ConsentLedger(tmp_path / "ledger.sqlite")
    class Store:
        def record(self, *args): return args
        def search(self, *args):
            self.search_args = args
            return []
    store = Store()
    gate = PersonalContextGate(ledger, store)
    ledger.grant("u", "s", "memory_capture", "u")
    ledger.grant("u", "s", "memory_retrieval", "u")
    with pytest.raises(ValueError):
        gate.record("u", "s", "  ", "p")
    with pytest.raises(ValueError):
        gate.record("u", "s", "content", "  ")
    with pytest.raises(ValueError):
        gate.record("u", "s", "content", "p", -1)
    with pytest.raises(ValueError):
        gate.search("u", "s", "")
    for bad_limit in (0, 101, True, "2"):
        with pytest.raises(ValueError):
            gate.search("u", "s", "term", bad_limit)
    recorded = gate.record("u", "s", "valid", "p", 0)
    assert recorded[:2] == ("personal_context", "valid")
    assert recorded[2].startswith(gate._scope_prefix("u", "s")) and recorded[3] == 0
    assert gate.search("u", "s", "valid", 1) == []
    assert store.search_args == ("valid", 20)
    ledger.close()


def test_personal_context_isolated_by_subject_and_scope(tmp_path):
    from types import SimpleNamespace
    class Store:
        def __init__(self): self.rows=[]
        def record(self, source, content, provenance, sensitivity):
            row=SimpleNamespace(experience=SimpleNamespace(content=content,provenance_ref=provenance))
            self.rows.append(row)
            return row
        def search(self, query, limit):
            return [r for r in self.rows if query.casefold() in r.experience.content.casefold()][:limit]
    ledger=ConsentLedger(tmp_path/"isolation.db")
    store=Store()
    gate=PersonalContextGate(ledger,store)
    for subject,scope in (("user1","private"),("user1","shared"),("user2","private")):
        ledger.grant(subject,scope,"memory_capture","actor")
        ledger.grant(subject,scope,"memory_retrieval","actor")
    gate.record("user1","private","secret needle","src")
    gate.record("user1","shared","shared needle","src")
    gate.record("user2","private","other person needle","src")
    result=gate.search("user1","private","needle",10)
    assert [r.experience.content for r in result]==["secret needle"]
    assert gate.search("user1","shared","needle",10)[0].experience.content=="shared needle"
    assert gate.search("user2","private","needle",10)[0].experience.content=="other person needle"
    ledger.close()
