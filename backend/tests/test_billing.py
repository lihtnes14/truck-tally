from decimal import Decimal
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import db
from app.main import app
from app.services.llm_service import _normalize_date_dmy
from app.services.stt_service import TranscriptResult


def _setup_temp_db(tmp_path):
    test_db = tmp_path / "test_voicebill.db"
    db.init_db(test_db)
    return test_db


def test_normalize_date_dmy():
    assert _normalize_date_dmy("2026-11-30") == "30-11-2026"
    assert _normalize_date_dmy("30-11-2026") == "30-11-2026"
    assert _normalize_date_dmy("30/11/2026") == "30-11-2026"
    assert _normalize_date_dmy(None) is None


def test_sessions_and_entries_persist_with_decimal_totals(tmp_path, monkeypatch):
    test_db = _setup_temp_db(tmp_path)
    monkeypatch.setattr(db, "DB_PATH", test_db)

    with TestClient(app) as client:
        # Create two separate sessions (like chats)
        s1 = client.post("/api/sessions", json={"customer_name": "ABC Steels"}).json()["session"]
        s2 = client.post("/api/sessions", json={"customer_name": "XYZ Traders"}).json()["session"]

        assert s1["id"] != s2["id"]
        assert s1["bill_number"] != s2["bill_number"]

        # Add entries to session 1
        res = client.post(
            f"/api/sessions/{s1['id']}/entries",
            json={"date": "30-11-2026", "dc_number": "DC-101", "route": "Unit A → Guindy → Unit B", "price": 1700.50},
        )
        assert res.status_code == 200
        res = client.post(
            f"/api/sessions/{s1['id']}/entries",
            json={"date": "30-11-2026", "dc_number": "DC-102", "route": "Chennai → Hosur", "price": 800.25},
        )
        session1 = res.json()["session"]
        assert len(session1["entries"]) == 2
        assert session1["entries"][0]["session_id"] == s1["id"]
        assert session1["entries"][0]["date"] == "30-11-2026"
        assert Decimal(str(session1["total"])) == Decimal("2500.75")

        # Update an entry
        entry_id = session1["entries"][0]["id"]
        upd = client.patch(
            f"/api/sessions/{s1['id']}/entries/{entry_id}",
            json={"price": 2000, "dc_number": "DC-999"},
        ).json()["session"]
        assert upd["entries"][0]["dc_number"] == "DC-999"
        assert upd["total"] == 2800.25

        # Session 2 remains isolated
        s2_data = client.get(f"/api/sessions/{s2['id']}").json()["session"]
        assert s2_data["entries"] == []
        assert s2_data["total"] == 0.0


def test_voice_endpoint_saves_entry_in_session(tmp_path, monkeypatch):
    test_db = _setup_temp_db(tmp_path)
    monkeypatch.setattr(db, "DB_PATH", test_db)

    fake_stt = TranscriptResult(text="DC 452 Unit A to Unit B 1500", language="en-IN", alternatives=["DC 452 Unit A to Unit B 1500"])
    fake_llm = {
        "dc_number": "452",
        "stops": ["Unit A", "Unit B"],
        "route": "Unit A → Unit B",
        "price": 1500.0,
        "date": "30-11-2026",
    }

    with TestClient(app) as client:
        s1 = client.post("/api/sessions", json={"customer_name": "PA Client"}).json()["session"]
        with patch("app.routers.billing.transcribe_wav_bytes", return_value=fake_stt), patch(
            "app.routers.billing.extract_trip_fields", return_value=fake_llm
        ):
            res = client.post(
                f"/api/sessions/{s1['id']}/voice",
                files={"audio": ("mic.wav", b"RIFF0000WAVE", "audio/wav")},
                data={"language": "ta-IN"},
            )
        assert res.status_code == 200
        body = res.json()
        assert body["transcript"] == fake_stt.text
        assert len(body["session"]["entries"]) == 1
        assert body["session"]["entries"][0]["dc_number"] == "452"
        assert body["session"]["entries"][0]["date"] == "30-11-2026"
        assert body["session"]["total"] == 1500.0
