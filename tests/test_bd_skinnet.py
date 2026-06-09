"""
tests/test_bd_skinnet.py — model/bd_skinnet.py

The real Swin+CBAM weights are a large HF download, so these tests exercise
predict()'s post-processing (preprocess → softmax → top-2 → label mapping)
with a lightweight stub model that returns fixed logits. This verifies the
exact response contract backend.services._predict_image depends on.
"""

import numpy as np
import pytest

torch = pytest.importorskip("torch")
bd = pytest.importorskip("model.bd_skinnet")
from model.disease_labels import CLASS_NAMES, NUM_CLASSES


class StubModel:
    """Returns fixed logits regardless of input — exercises predict() only."""

    def __init__(self, logits):
        self._logits = torch.tensor([logits], dtype=torch.float32)

    def __call__(self, _tensor):
        return self._logits


def _rgb_image():
    return (np.random.rand(64, 64, 3) * 255).astype(np.uint8)


def test_predict_keys_and_types():
    # Tinea (idx 6) highest, Eczema (idx 2) second
    logits = [0.0] * NUM_CLASSES
    logits[6], logits[2] = 5.0, 3.0
    out = bd.predict(StubModel(logits), _rgb_image())

    assert set(out.keys()) == {"disease_class", "confidence", "top2"}
    assert out["disease_class"] == "Tinea"
    assert isinstance(out["confidence"], float)
    assert len(out["top2"]) == 2


def test_predict_top1_is_argmax():
    logits = [0.0] * NUM_CLASSES
    logits[4] = 9.0  # Scabies
    out = bd.predict(StubModel(logits), _rgb_image())
    assert out["disease_class"] == CLASS_NAMES[4]
    assert out["top2"][0]["class"] == CLASS_NAMES[4]


def test_predict_top2_ordered_descending():
    logits = [0.0] * NUM_CLASSES
    logits[6], logits[2] = 5.0, 3.0
    out = bd.predict(StubModel(logits), _rgb_image())
    assert out["top2"][0]["confidence"] >= out["top2"][1]["confidence"]
    assert out["top2"][0]["class"] == "Tinea"
    assert out["top2"][1]["class"] == "Eczema"


def test_predict_confidence_is_softmax_probability():
    logits = [0.0] * NUM_CLASSES
    logits[3] = 10.0  # Normal — dominates softmax
    out = bd.predict(StubModel(logits), _rgb_image())
    assert 0.0 <= out["confidence"] <= 1.0
    assert out["confidence"] > 0.9


def test_predict_accepts_pil_image():
    from PIL import Image
    img = Image.fromarray(_rgb_image())
    logits = [0.0] * NUM_CLASSES
    logits[0] = 4.0
    out = bd.predict(StubModel(logits), img)
    assert out["disease_class"] == CLASS_NAMES[0]
