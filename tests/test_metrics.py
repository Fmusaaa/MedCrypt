from __future__ import annotations

import math

import numpy as np
import pytest

from evaluation.diagnostic_fidelity import compare_predictions
from evaluation.metrics import bits_per_pixel, changed_pixels, mse, psnr, region_mse, ssim
from evaluation.steganalysis import chi_square_attack, chi_square_max_prefix, roc_auc, rs_analysis
from services.demo_service import synthetic_chest_phantom


def test_quality_metrics_reflect_real_pixel_changes() -> None:
    original = np.zeros((16, 16), dtype=np.uint8)
    changed = original.copy()
    changed[0, 0] = 1

    assert mse(original, original) == 0.0 and math.isinf(psnr(original, original))
    assert mse(original, changed) == pytest.approx(1 / 256)
    assert psnr(original, changed) == pytest.approx(10 * math.log10(255**2 * 256))
    assert psnr(original, changed, data_range=4095) > psnr(original, changed)
    assert ssim(original, changed) < 1.0 and ssim(original, original) == 1.0
    with pytest.raises(ValueError):
        mse(original, changed[:8])


def test_region_metrics() -> None:
    original = np.zeros((8, 8), dtype=np.uint8)
    changed = original.copy()
    changed[0, 0] = 1
    region = np.zeros((8, 8), dtype=bool)
    region[4:, 4:] = True

    assert region_mse(original, changed, region) == 0.0
    assert region_mse(original, changed, ~region) > 0.0
    assert region_mse(original, changed, np.zeros((8, 8), dtype=bool)) == 0.0
    assert changed_pixels(original, changed) == 1 and changed_pixels(original, changed, region) == 0
    assert bits_per_pixel(64, 64) == 1.0


def _embed(pixels: np.ndarray, rate: float, rng: np.random.Generator) -> np.ndarray:
    flat = pixels.copy().reshape(-1)
    chosen = rng.permutation(flat.size)[: int(rate * flat.size)]
    flat[chosen] = (flat[chosen] & 0xFE) | rng.integers(0, 2, chosen.size, dtype=np.uint8)
    return flat.reshape(pixels.shape)


def test_rs_analysis_tracks_the_embedding_rate() -> None:
    cover = synthetic_chest_phantom(512, seed=1).pixels
    rng = np.random.default_rng(0)

    assert abs(rs_analysis(cover).estimated_rate) < 0.05
    for rate in (0.25, 0.5):
        assert rs_analysis(_embed(cover, rate, rng)).estimated_rate == pytest.approx(rate, abs=0.06)
    asymmetries = [rs_analysis(_embed(cover, rate, rng)).asymmetry for rate in (0.0, 0.2, 0.5, 0.8)]
    assert asymmetries == sorted(asymmetries)


def test_chi_square_detects_full_and_sequential_embedding() -> None:
    cover = synthetic_chest_phantom(512, seed=1).pixels
    rng = np.random.default_rng(1)
    flat = cover.copy().reshape(-1)
    head = flat.size // 10
    flat[:head] = (flat[:head] & 0xFE) | rng.integers(0, 2, head, dtype=np.uint8)

    assert chi_square_attack(cover).p_embedding < 0.05
    assert chi_square_attack(_embed(cover, 1.0, rng)).p_embedding > 0.95
    assert chi_square_max_prefix(flat.reshape(cover.shape)) > 0.95
    assert chi_square_max_prefix(cover) < 0.05
    assert chi_square_attack(np.zeros((32, 32), dtype=np.uint8)).p_embedding == 0.0


def test_roc_auc() -> None:
    assert roc_auc(np.array([0.1, 0.2]), np.array([0.8, 0.9])) == 1.0
    assert roc_auc(np.array([0.8, 0.9]), np.array([0.1, 0.2])) == 0.0
    assert roc_auc(np.array([0.5, 0.5]), np.array([0.5, 0.5])) == 0.5
    assert math.isnan(roc_auc(np.array([]), np.array([1.0])))


def test_diagnostic_fidelity_comparison() -> None:
    original, stego = np.zeros((4, 4)), np.ones((4, 4))

    def predictor(pixels: np.ndarray) -> dict[str, float]:
        return {"Nodule": 0.6 + 0.004 * float(pixels.mean()), "Mass": 0.3}

    result = compare_predictions(predictor, original, stego)
    assert result.top_label_same and result.top_label_original == "Nodule"
    assert result.max_abs_delta == pytest.approx(0.004) and result.max_delta_label == "Nodule"
    with pytest.raises(ValueError):
        compare_predictions(lambda pixels: {}, original, stego)
