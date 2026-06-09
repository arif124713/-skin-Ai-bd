"""
tests/test_analytics_db.py — analytics/db.py

Anonymised SQLite usage analytics. Tests run against a temp DB (monkeypatched
_DB_PATH) so the real analytics file is never touched. Verifies the
never-raises contract, field truncation, and the /docs summary aggregation.
"""

import importlib

import pytest

import analytics.db as adb


@pytest.fixture
def temp_db(tmp_path, monkeypatch):
    """Point the module at a throwaway SQLite file for each test."""
    db_file = tmp_path / "test_analytics.db"
    monkeypatch.setattr(adb, "_DB_PATH", str(db_file))
    return db_file


# ── log_event ───────────────────────────────────────────────────────────────────

def test_log_event_creates_db_and_row(temp_db):
    adb.log_event("triage", disease_class="Tinea", tier=1, conf_bucket="high")
    assert temp_db.exists()
    summary = adb.get_summary()
    assert summary["total_triage"] == 1


def test_log_event_never_raises_on_bad_path(monkeypatch):
    # Unwritable path → must swallow the error, not crash the app
    monkeypatch.setattr(adb, "_DB_PATH", "/nonexistent_dir/x/y/z.db")
    adb.log_event("triage")  # should simply do nothing


def test_log_event_truncates_long_fields(temp_db):
    adb.log_event("x" * 100, disease_class="d" * 200, lang="l" * 50)
    con = adb._get_conn()
    row = con.execute(
        "SELECT event_type, disease_class, lang FROM events"
    ).fetchone()
    con.close()
    assert len(row[0]) == 32
    assert len(row[1]) == 64
    assert len(row[2]) == 8


def test_log_event_coerces_numeric(temp_db):
    adb.log_event("rag", tier=2, rag_chunks=5)
    con = adb._get_conn()
    row = con.execute("SELECT tier, rag_chunks FROM events").fetchone()
    con.close()
    assert row == (2, 5)


# ── get_summary ───────────────────────────────────────────────────────────────

def test_get_summary_empty_db(temp_db):
    s = adb.get_summary()
    assert s == {
        "total_triage": 0,
        "total_rag": 0,
        "total_voice": 0,
        "top_diseases": [],
        "tier_distribution": {},
    }


def test_get_summary_counts_by_type(temp_db):
    adb.log_event("triage", disease_class="Tinea", tier=1)
    adb.log_event("triage", disease_class="Tinea", tier=1)
    adb.log_event("rag")
    adb.log_event("voice")
    s = adb.get_summary()
    assert s["total_triage"] == 2
    assert s["total_rag"] == 1
    assert s["total_voice"] == 1


def test_get_summary_top_diseases_ranked(temp_db):
    for _ in range(3):
        adb.log_event("triage", disease_class="Scabies", tier=2)
    adb.log_event("triage", disease_class="Eczema", tier=2)
    top = adb.get_summary()["top_diseases"]
    assert top[0] == ("Scabies", 3)


def test_get_summary_tier_distribution_excludes_zero(temp_db):
    adb.log_event("triage", disease_class="Normal", tier=0)
    adb.log_event("triage", disease_class="Tinea", tier=1)
    dist = adb.get_summary()["tier_distribution"]
    assert 0 not in dist
    assert dist.get(1) == 1


def test_get_summary_safe_on_error(monkeypatch):
    monkeypatch.setattr(adb, "_DB_PATH", "/nonexistent_dir/x/y.db")
    s = adb.get_summary()
    assert s["total_triage"] == 0
