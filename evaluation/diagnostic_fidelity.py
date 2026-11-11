"""Diagnostic-fidelity comparison for research question RQ5.

A pretrained chest-radiograph classifier is run on the original and on the
stego image. The stego image passes when the top label is unchanged and no
pathology probability moves by 0.01 or more.

The classifier is an optional dependency (``torchxrayvision``); nothing in
the MedCrypt application imports it.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

import numpy as np

from core.errors import DependencyUnavailableError

Predictor = Callable[[np.ndarray], Mapping[str, float]]
MAX_ABS_DELTA_LIMIT = 0.01


@dataclass(frozen=True, slots=True)
class FidelityResult:
    top_label_original: str
    top_label_stego: str
    top_label_same: bool
    max_abs_delta: float
    max_delta_label: str


def compare_predictions(predictor: Predictor, original: np.ndarray, stego: np.ndarray) -> FidelityResult:
    """Compare a classifier's probabilities on an original/stego pair."""

    first = dict(predictor(original))
    second = dict(predictor(stego))
    if not first or set(first) != set(second):
        raise ValueError("Model harus mengembalikan himpunan label yang sama dan tidak kosong.")
    deltas = {label: abs(float(first[label]) - float(second[label])) for label in first}
    worst = max(deltas, key=deltas.__getitem__)
    top_original = max(first, key=first.__getitem__)
    top_stego = max(second, key=second.__getitem__)
    return FidelityResult(top_original, top_stego, top_original == top_stego, deltas[worst], worst)


def load_torchxrayvision_predictor(weights: str = "densenet121-res224-nih") -> Predictor:
    """Build a predictor from torchxrayvision's NIH-pretrained DenseNet-121.

    Requires ``pip install torchxrayvision`` (which pulls in PyTorch) and
    downloads the published model weights on first use.
    """

    try:
        import torch
        import torchvision
        import torchxrayvision as xrv
    except ImportError as exc:
        raise DependencyUnavailableError(
            "RQ5 membutuhkan paket opsional: pip install torchxrayvision"
        ) from exc

    model = xrv.models.DenseNet(weights=weights)
    model.eval()
    transform = torchvision.transforms.Compose(
        [xrv.datasets.XRayCenterCrop(), xrv.datasets.XRayResizer(224)]
    )

    def predict(pixels: np.ndarray) -> dict[str, float]:
        maximum = float(np.iinfo(pixels.dtype).max)
        normalized = xrv.datasets.normalize(pixels.astype(np.float32), maximum)
        tensor = torch.from_numpy(transform(normalized[None, ...]))[None, ...]
        with torch.no_grad():
            output = model(tensor)[0].cpu().numpy()
        return {
            label: float(value) for label, value in zip(model.pathologies, output, strict=True) if label
        }

    return predict
