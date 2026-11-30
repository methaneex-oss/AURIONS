import copy
import pytest
from aurions_ml.offline_sync import OfflineSyncLedger, SyncProtocolError


def test_two_peer_offline_exchange_duplicate_and_reorder(tmp_path):
    key=b"k"*32
    a=OfflineSyncLedger("A",str(tmp_path/"a.db"),key)
    b=OfflineSyncLedger("B",str(tmp_path/"b.db"),key)
    one=a.publish("memory_event",{"value":"one"})
    two=a.publish("memory_event",{"value":"two"})
    assert b.ingest(two)=="accepted"
    assert b.ingest(one)=="accepted"
    assert b.ingest(one)=="duplicate"
    assert [e["sequence"] for e in b.events("A")] == [1,2]
    b_event=b.publish("memory_event",{"value":"from B"})
    assert a.ingest(b_event)=="accepted"
    assert len(a.events("B"))==1
    assert len(a.events("A"))==2
    assert len(a.pending())==2
    a.mark_delivered(one["event_id"])
    assert len(a.pending())==1
    a.close(); b.close()


def test_peer_sync_authentication_and_envelope_validation(tmp_path):
    a=OfflineSyncLedger("A",str(tmp_path/"a.db"),b"x"*32)
    b=OfflineSyncLedger("B",str(tmp_path/"b.db"),b"x"*32)
    m=a.publish("fact",{"n":1})
    altered=copy.deepcopy(m); altered["payload"]["n"]=2
    with pytest.raises(SyncProtocolError): b.ingest(altered)
    with pytest.raises(SyncProtocolError): b.ingest({**m,"version":999})
    wrong_key=OfflineSyncLedger("C",str(tmp_path/"c.db"),b"z"*32)
    with pytest.raises(SyncProtocolError): wrong_key.ingest(m)
    with pytest.raises(SyncProtocolError): b.ingest({**m,"origin_node":"B"})
    a.close(); b.close(); wrong_key.close()
