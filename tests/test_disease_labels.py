"""
tests/test_disease_labels.py — model/disease_labels.py

Pure data + lookup helpers. No external deps. Verifies the 8-class label
table, Bengali map, tier map, and the get_* fallbacks behave as the rest of
the app (severity engine, graph, UI) assumes.
"""

import pytest

from model import disease_labels as dl


# ── Label table integrity ──────────────────────────────────────────────────────

def test_eight_classes():
    assert dl.NUM_CLASSES == 8
    assert len(dl.CLASS_NAMES) == 8


def test_class_names_unique():
    assert len(set(dl.CLASS_NAMES)) == len(dl.CLASS_NAMES)


def test_normal_class_present():
    # severity.engine special-cases "Normal" → must exist verbatim
    assert "Normal" in dl.CLASS_NAMES


def test_class_names_alphabetical():
    # Class index order must match the notebook's alphabetical CLASS_TO_IDX
    assert dl.CLASS_NAMES == sorted(dl.CLASS_NAMES)


# ── Bengali map ─────────────────────────────────────────────────────────────────

def test_every_class_has_bengali():
    for name in dl.CLASS_NAMES:
        assert name in dl.DISEASE_BENGALI
        assert dl.DISEASE_BENGALI[name].strip()


def test_get_bengali_known():
    assert dl.get_bengali("Scabies") == "খোস-পাঁচড়া"


def test_get_bengali_unknown_returns_input():
    assert dl.get_bengali("Psoriasis") == "Psoriasis"


# ── Tier map ────────────────────────────────────────────────────────────────────

def test_every_class_has_tier():
    for name in dl.CLASS_NAMES:
        assert name in dl.DISEASE_TIER


def test_tier_values_in_range():
    assert all(0 <= t <= 3 for t in dl.DISEASE_TIER.values())


def test_normal_is_tier_zero():
    assert dl.get_tier("Normal") == 0


def test_get_tier_known():
    assert dl.get_tier("Atopic_Dermatitis") == 2


def test_get_tier_unknown_defaults_to_2():
    # Unknown disease must default to the cautious "Upazila" tier, never 0
    assert dl.get_tier("Melanoma") == 2
