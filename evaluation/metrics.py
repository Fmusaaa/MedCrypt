"""Image-quality metrics calculated from actual original and stego arrays."""

from __future__ import annotations

import math

import numpy as np

from core.errors import DependencyUnavailableError


def _same_shape(original: np.ndarray, stego: np.ndarray) -> None:
    if original.shape != stego.shape:
        raise ValueError("Metrik citra membutuhkan dimensi yang sama.")


def mse(original: np.ndarray, stego: np.ndarray) -> float:
    """Mean squared error over every pixel."""

    _same_shape(original, stego)
    difference = original.astype(np.float64) - stego.astype(np.float64)
    return float(np.mean(difference * difference))


def psnr(original: np.ndarray, stego: np.ndarray, data_range: float = 255.0) -> float:
    """Peak signal-to-noise ratio in dB; ``inf`` for identical images."""

    measured = mse(original, stego)
    if measured == 0:
        return math.inf
    return float(10.0 * math.log10(data_range * data_range / measured))


def ssim(original: np.ndarray, stego: np.ndarray, data_range: float = 255.0) -> float:
    """Structural similarity from the approved scikit-image implementation."""

    _same_shape(original, stego)
    try:
        from skimage.metrics import structural_similarity
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise DependencyUnavailableError("scikit-image dibutuhkan untuk menghitung SSIM.") from exc
    if min(original.shape[:2]) < 7:
        raise ValueError("SSIM membutuhkan citra minimal 7 x 7 piksel.")
    return float(structural_similarity(original, stego, data_range=data_range))


def region_mse(original: np.ndarray, stego: np.ndarray, region: np.ndarray) -> float:
    """MSE restricted to ``region``; 0.0 means the region is bit-identical."""

    _same_shape(original, stego)
    if region.shape != original.shape:
        raise ValueError("Region harus berukuran sama dengan citra.")
    if not region.any():
        return 0.0
    difference = original[region].astype(np.float64) - stego[region].astype(np.float64)
    return float(np.mean(difference * difference))


def changed_pixels(original: np.ndarray, stego: np.ndarray, region: np.ndarray | None = None) -> int:
    """Number of pixels whose value differs, optionally within ``region``."""

    _same_shape(original, stego)
    changed = original != stego
    if region is not None:
        changed &= region
    return int(np.count_nonzero(changed))


def bits_per_pixel(embedded_bits: int, total_pixels: int) -> float:
    if total_pixels <= 0:
        raise ValueError("Jumlah piksel harus positif.")
    return embedded_bits / total_pixels
