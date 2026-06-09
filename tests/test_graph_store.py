"""
tests/test_graph_store.py — graph/store.py

Kuzu is an optional dependency. These tests focus on:
  1. Seed-data integrity — the hardcoded clinical knowledge that gets loaded
     into the graph must be internally consistent (this needs no kuzu).
  2. Graceful degradation — every query helper returns empty when the graph
     is unavailable, so the app never crashes when kuzu is absent.
"""

import pytest

import graph.store as gs


# ── Seed-data integrity (no kuzu required) ──────────────────────────────────────

DISEASE_NAMES = {name for name, _, _ in gs._DISEASES}
SYMPTOM_NAMES = {name for name, _, _ in gs._SYMPTOMS}
BODY_PART_NAMES = {name for name, _ in gs._BODY_PARTS}


def test_seven_diseases():
    assert len(gs._DISEASES) == 7


def test_disease_symptoms_reference_real_symptoms():
    for disease, symptoms in gs._DISEASE_SYMPTOMS.items():
        assert disease in DISEASE_NAMES
        for s in symptoms:
            assert s in SYMPTOM_NAMES, f"{disease} → unknown symptom {s}"


def test_disease_parts_reference_real_body_parts():
    for disease, parts in gs._DISEASE_PARTS.items():
        assert disease in DISEASE_NAMES
        for p in parts:
            assert p in BODY_PART_NAMES, f"{disease} → unknown body part {p}"


def test_escalation_symptoms_flagged_consistently():
    flagged = {name for name, _, is_esc in gs._SYMPTOMS if is_esc}
    assert flagged == gs._ESCALATION_SYMPTOMS


def test_every_disease_has_a_tier():
    for disease in DISEASE_NAMES:
        assert disease in gs._DISEASE_TIER
        assert 1 <= gs._DISEASE_TIER[disease] <= 3


def test_disease_sources_are_known_sources():
    source_names = {name for name, _ in gs._SOURCES}
    for disease, srcs in gs._DISEASE_SOURCES.items():
        assert disease in DISEASE_NAMES
        for s in srcs:
            assert s in source_names


def test_symptom_names_unique():
    assert len(SYMPTOM_NAMES) == len(gs._SYMPTOMS)


# ── Graceful degradation when graph unavailable ────────────────────────────────

@pytest.fixture
def graph_unavailable(monkeypatch):
    monkeypatch.setattr(gs, "_available", False)


def test_is_available_false_by_default(graph_unavailable):
    assert gs.is_available() is False


def test_get_symptoms_empty_when_unavailable(graph_unavailable):
    assert gs.get_symptoms("Scabies") == []


def test_get_body_parts_empty_when_unavailable(graph_unavailable):
    assert gs.get_body_parts("Scabies") == []


def test_get_related_empty_when_unavailable(graph_unavailable):
    assert gs.get_related("Scabies") == []


def test_get_stats_empty_when_unavailable(graph_unavailable):
    assert gs.get_stats() == {}


def test_build_graph_idempotent_via_flag(monkeypatch, tmp_path):
    # If the seed flag exists, build_graph must short-circuit to True without
    # ever touching kuzu (proving idempotency / no rebuild).
    flag = tmp_path / ".graph_seeded"
    flag.write_text("ok")
    monkeypatch.setattr(gs, "_SEED_FLAG", str(flag))
    assert gs.build_graph() is True
    assert gs.is_available() is True
