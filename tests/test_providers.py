"""
tests/test_providers.py — telemedicine/providers.py

The provider registry, HandoffPayload, the session→payload builder, and the
Phase-3 stub contract (stubs must raise on handoff, never silently no-op).
Importing telemedicine triggers provider registration as a side effect.
"""

import pytest

import telemedicine  # noqa: F401 — registers DocTime + Phase-3 stubs
from telemedicine import providers as P
from telemedicine.providers import HandoffPayload


# ── Registry ────────────────────────────────────────────────────────────────────

def test_registry_populated():
    assert P.REGISTRY  # non-empty after import


def test_phase3_stubs_registered():
    for name in ("praava health", "medical", "maya"):
        assert name in P.REGISTRY


def test_get_provider_case_insensitive():
    a = P.get_provider("Praava Health")
    b = P.get_provider("praava health")
    assert a is b


def test_get_provider_unknown_raises():
    with pytest.raises(KeyError):
        P.get_provider("nonexistent-clinic")


# ── Phase-3 stub contract ──────────────────────────────────────────────────────

@pytest.fixture
def payload():
    return HandoffPayload(
        patient_name="Test",
        patient_age="30",
        chief_complaint="rash",
        ai_disease_en="Tinea",
        ai_disease_bn="দাদ",
        confidence=0.82,
        tier=1,
        tier_label_en="NON-URGENT",
        tier_label_bn="জরুরি নয়",
        facility_type="Local Pharmacy",
    )


def test_stub_not_available():
    assert P.get_provider("maya").available is False


@pytest.mark.parametrize("name", ["praava health", "medical", "maya"])
def test_stub_handoff_raises(name, payload):
    prov = P.get_provider(name)
    with pytest.raises(NotImplementedError):
        prov.deep_link(payload)
    with pytest.raises(NotImplementedError):
        prov.whatsapp_url(payload)
    with pytest.raises(NotImplementedError):
        prov.qr_payload(payload)
    with pytest.raises(NotImplementedError):
        prov.prefilled_message(payload)


# ── payload_from_session ────────────────────────────────────────────────────────

def test_payload_none_before_diagnosis():
    assert P.payload_from_session({}) is None
    assert P.payload_from_session({"prediction": {"disease": "Tinea"}}) is None


def test_payload_built_from_session():
    session = {
        "prediction": {"disease": "Scabies", "confidence": 0.77},
        "tier_result": {"tier": 2, "urgency_label": "ROUTINE", "facility": "Upazila Health Complex"},
        "history": {"patient_name": "Karim", "patient_age": 40, "chief_complaint": "itching"},
        "pdf_bytes": b"%PDF-1.4",
    }
    p = P.payload_from_session(session)
    assert p.patient_name == "Karim"
    assert p.patient_age == "40"          # coerced to str
    assert p.chief_complaint == "itching"
    assert p.ai_disease_en == "Scabies"
    assert p.ai_disease_bn == "খোস-পাঁচড়া"  # via get_bengali
    assert p.confidence == pytest.approx(0.77)
    assert p.tier == 2
    assert p.tier_label_en == "ROUTINE"
    assert p.tier_label_bn == "নিয়মিত"
    assert p.facility_type == "Upazila Health Complex"
    assert p.referral_pdf_bytes == b"%PDF-1.4"


def test_payload_defaults_when_history_empty():
    session = {
        "prediction": {"disease": "Eczema", "confidence": 0.5},
        "tier_result": {"tier": 1, "urgency_label": "NON-URGENT", "facility": "Local Pharmacy"},
    }
    p = P.payload_from_session(session)
    assert p.patient_name == "Patient"
    assert p.chief_complaint == "Skin condition assessment"


def test_handoff_payload_is_frozen(payload):
    with pytest.raises(Exception):
        payload.patient_name = "changed"
