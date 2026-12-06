import sqlite3

from dashlight.web.store import Store

OLD_SCHEMA = """
CREATE TABLE scans (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, vin TEXT, mil_on INTEGER,
    dtc_count INTEGER, codes TEXT NOT NULL, data TEXT NOT NULL);
CREATE TABLE recordings (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, started REAL NOT NULL,
    ended REAL, vin TEXT, sensors TEXT NOT NULL);
CREATE TABLE samples (recording_id INTEGER NOT NULL REFERENCES recordings(id) ON DELETE CASCADE,
    t REAL NOT NULL, name TEXT NOT NULL, value REAL);
INSERT INTO recordings (name, started, vin, sensors) VALUES ('old drive', 1.0, 'A', '["RPM"]');
"""


def test_events_roundtrip_and_filter(tmp_path):
    st = Store(tmp_path)
    a = st.add_event("clear", "A", {"n": 1}, ts=10)
    st.add_event("clear_detected", "A", {"n": 2}, ts=20)
    st.add_event("clear", "B", {"n": 3}, ts=30)
    c = st.add_event("clear", "A", {"n": 4}, ts=40)
    got = st.events(vin="A", types=["clear"])
    assert [e["id"] for e in got] == [c, a]
    assert got[0] == {"id": c, "ts": 40, "vin": "A", "type": "clear", "data": {"n": 4}}
    st.update_event(a, {"n": 99})
    assert st.events(vin="A", types=["clear"])[1]["data"] == {"n": 99}
    assert len(st.events()) == 4
    assert len(st.events(limit=2)) == 2


def test_recording_auto_flag(tmp_path):
    st = Store(tmp_path)
    st.start_recording("manual", ["RPM"], "A")
    rid = st.start_recording("Drive", ["RPM"], "A", auto=True)
    recs = {r["id"]: r for r in st.recordings()}
    assert recs[rid]["auto"] is True
    assert [r["auto"] for r in recs.values() if r["id"] != rid] == [False]
    assert st.recording(rid)["auto"] is True


def test_old_database_gains_auto_column(tmp_path):
    db = sqlite3.connect(tmp_path / "history.db")
    db.executescript(OLD_SCHEMA)
    db.close()
    st = Store(tmp_path)
    assert st.recordings()[0]["auto"] is False
    assert st.events() == []


def test_auto_record_default_on(tmp_path):
    assert Store(tmp_path).settings()["auto_record"] is True
