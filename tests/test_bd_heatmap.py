"""
tests/test_bd_heatmap.py — map/bd_heatmap.py

Division-level burden data + the pure accessors. The folium render is not
tested here (lazy folium import, visual output); the data contracts the UI
relies on are.
"""

import pytest

from map import bd_heatmap as hm


def test_eight_divisions():
    assert len(hm.DIVISIONS) == 8


def test_division_coords_plausible_for_bangladesh():
    for lat, lon in hm.DIVISIONS.values():
        assert 20.0 <= lat <= 27.0
        assert 88.0 <= lon <= 93.0


def test_get_all_diseases_matches_color_map():
    assert hm.get_all_diseases() == list(hm.DISEASE_COLORS.keys())


def test_burden_uses_only_valid_levels():
    for div_data in hm.BURDEN.values():
        for level in div_data.values():
            assert level in hm.LEVEL_WEIGHT


def test_get_division_stats_returns_all_divisions():
    rows = hm.get_division_stats("Tinea")
    assert len(rows) == len(hm.DIVISIONS)
    assert {r["division"] for r in rows} == set(hm.DIVISIONS)


def test_get_division_stats_sorted_desc_by_weight():
    rows = hm.get_division_stats("Scabies")
    weights = [r["weight"] for r in rows]
    assert weights == sorted(weights, reverse=True)


def test_get_division_stats_weight_matches_level():
    for r in hm.get_division_stats("Eczema"):
        assert r["weight"] == hm.LEVEL_WEIGHT[r["level"]]


def test_get_division_stats_unknown_disease_defaults_low():
    rows = hm.get_division_stats("NoSuchDisease")
    assert all(r["level"] == "L" and r["weight"] == 1 for r in rows)


def test_level_weight_ordering():
    assert hm.LEVEL_WEIGHT["H"] > hm.LEVEL_WEIGHT["M"] > hm.LEVEL_WEIGHT["L"]
