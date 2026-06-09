"""
tests/test_voice_pipeline.py — voice/pipeline.py (helper logic)

The Whisper transcription path needs faster_whisper (a heavy optional dep) and
real audio, so it is not exercised here. These tests cover the pure helpers
that gate and clean transcription output: history shaping, JSON fence
stripping, audio-quality gating, script-leak detection, and hallucination
detection. test_voice_gemini.py covers extract_patient_history.
"""

from types import SimpleNamespace

import numpy as np
import pytest

from voice import pipeline as vp


# ── _empty_history / _validate_fields ──────────────────────────────────────────

def test_empty_history_has_all_keys():
    h = vp._empty_history()
    assert set(h.keys()) == set(vp._HISTORY_KEYS.keys())


def test_empty_history_types():
    h = vp._empty_history()
    assert h["symptoms"] == [] and h["chief_complaint"] == ""


def test_validate_fields_fills_missing():
    out = vp._validate_fields({"chief_complaint": "Itching"})
    assert out["chief_complaint"] == "Itching"
    assert out["symptoms"] == []
    assert out["patient_name"] == ""


def test_validate_fields_coerces_scalar_to_list():
    out = vp._validate_fields({"symptoms": "itching"})
    assert out["symptoms"] == ["itching"]


def test_validate_fields_coerces_nonstring_to_string():
    out = vp._validate_fields({"patient_age": 42})
    assert out["patient_age"] == "42"


def test_validate_fields_ignores_unknown_keys():
    out = vp._validate_fields({"unknown": "x", "chief_complaint": "Rash"})
    assert "unknown" not in out


# ── _strip_fences ───────────────────────────────────────────────────────────────

def test_strip_plain_passthrough():
    assert vp._strip_fences('{"a": 1}') == '{"a": 1}'


def test_strip_json_fence():
    raw = '```json\n{"a": 1}\n```'
    assert vp._strip_fences(raw) == '{"a": 1}'


def test_strip_bare_fence():
    raw = '```\n{"a": 1}\n```'
    assert vp._strip_fences(raw) == '{"a": 1}'


# ── _check_audio_quality ────────────────────────────────────────────────────────

def test_audio_empty():
    ok, rms, reason = vp._check_audio_quality(np.array([], dtype=np.float32))
    assert ok is False and reason == "empty"


def test_audio_none():
    ok, _, reason = vp._check_audio_quality(None)
    assert ok is False and reason == "empty"


def test_audio_too_short():
    arr = np.full(100, 0.1, dtype=np.float32)  # 100/16000 ≈ 0.006s
    ok, _, reason = vp._check_audio_quality(arr)
    assert ok is False and reason.startswith("too_short")


def test_audio_silence():
    arr = np.full(16000, 0.0001, dtype=np.float32)  # 1s but below RMS threshold
    ok, _, reason = vp._check_audio_quality(arr)
    assert ok is False and reason == "silence"


def test_audio_good():
    arr = np.full(16000, 0.1, dtype=np.float32)  # 1s, loud enough
    ok, rms, reason = vp._check_audio_quality(arr)
    assert ok is True and reason == "" and rms > vp._SILENCE_RMS_THRESHOLD


# ── _script_matches ─────────────────────────────────────────────────────────────

def test_script_matches_bengali():
    assert vp._script_matches("চুলকানি হচ্ছে", "bn") is True


def test_script_mismatch_latin_for_bengali():
    assert vp._script_matches("hello world", "bn") is False


def test_script_matches_english():
    assert vp._script_matches("hello", "en") is True


def test_script_unknown_language_passes():
    assert vp._script_matches("anything", "hi") is True


def test_script_empty_text_passes():
    assert vp._script_matches("", "bn") is True


# ── _is_hallucinated ────────────────────────────────────────────────────────────

def test_clean_text_not_hallucinated():
    assert vp._is_hallucinated("আমার ত্বকে চুলকানি হচ্ছে") is False


def test_empty_not_hallucinated():
    assert vp._is_hallucinated("") is False


def test_box_chars_are_hallucinated():
    assert vp._is_hallucinated("□□□ noise ◆") is True


def test_replacement_char_is_hallucinated():
    assert vp._is_hallucinated("text � here") is True


def test_repetition_is_hallucinated():
    assert vp._is_hallucinated("la la la la la") is True


# ── _filter_segments / _segs_to_text ───────────────────────────────────────────

def _seg(text, nsp):
    return SimpleNamespace(text=text, no_speech_prob=nsp)


def test_filter_segments_drops_high_no_speech():
    segs = [_seg("good", 0.1), _seg("noise", 0.9), _seg("ok", 0.2)]
    good, total = vp._filter_segments(segs)
    assert total == 3
    assert len(good) == 2


def test_filter_segments_threshold_boundary():
    # exactly at threshold is NOT < threshold → dropped
    segs = [_seg("a", vp._NO_SPEECH_PROB_MAX)]
    good, _ = vp._filter_segments(segs)
    assert good == []


def test_segs_to_text_joins_and_strips():
    segs = [_seg("  hello ", 0.0), _seg(" world  ", 0.0)]
    assert vp._segs_to_text(segs) == "hello world"
