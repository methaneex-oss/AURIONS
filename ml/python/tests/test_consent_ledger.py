from aurions_ml.consent_ledger import ConsentLedger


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
