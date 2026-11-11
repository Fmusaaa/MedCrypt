from __future__ import annotations

import numpy as np
import pytest

from core.errors import ImageValidationError
from core.roi import (
    MaskMode,
    anatomical_mask,
    build_mask,
    canonical_gray,
    dark_threshold_mask,
    otsu_threshold,
    whole_image_mask,
)
from services.demo_service import synthetic_chest_phantom, synthetic_chest_phantom_16bit


def test_exact_otsu_vectors() -> None:
    two_level = np.full((8, 8), 200, dtype=np.uint8)
    two_level[:4, :4] = 10
    assert otsu_threshold(two_level) == 10
    assert otsu_threshold(np.full((4, 4), 37, dtype=np.uint8)) == 37
    assert otsu_threshold(np.zeros((4, 4), dtype=np.uint8)) == 0

    rng = np.random.default_rng(0)
    bimodal = np.concatenate((rng.normal(40, 6, 5000), rng.normal(180, 10, 5000))).clip(0, 255).astype(np.uint8)
    assert 46 <= otsu_threshold(bimodal) < 160
    with pytest.raises(ImageValidationError):
        otsu_threshold(np.zeros((0,), dtype=np.uint8))


def test_canonical_gray_ignores_bit_zero_and_handles_depth() -> None:
    rng = np.random.default_rng(1)
    eight = rng.integers(0, 256, (16, 16), dtype=np.uint8)
    twelve = rng.integers(0, 4096, (16, 16), dtype=np.uint16)

    assert np.array_equal(canonical_gray(eight, 8), canonical_gray(eight ^ 1, 8))
    assert np.array_equal(canonical_gray(twelve, 12), canonical_gray(twelve ^ 1, 12))
    assert np.array_equal(canonical_gray(eight, 8), eight & 0xFE)
    assert np.array_equal(canonical_gray(twelve, 12), (twelve >> 4).astype(np.uint8))
    with pytest.raises(ImageValidationError):
        canonical_gray(eight, 12)
    with pytest.raises(ImageValidationError):
        canonical_gray(eight.astype(np.int16), 8)


def test_anatomical_mask_protects_lungs_body_nodule_and_marker(phantom) -> None:
    mask = anatomical_mask(phantom.pixels, 8)
    gray = canonical_gray(phantom.pixels, 8)

    assert mask.mode == MaskMode.ANATOMY
    assert not (phantom.lung_mask & ~mask.roi).any(), "every lung pixel must be inside the ROI"
    assert not (mask.roni & mask.roi).any() and not (mask.roni & mask.marker).any()
    assert (gray[mask.roni] <= mask.background_threshold).all()
    assert mask.background_threshold < mask.body_threshold
    x, y, width, height = phantom.nodule_bbox
    assert mask.roi[y : y + height, x : x + width].all()
    assert mask.marker.any() and not mask.roni[phantom.pixels >= 240].any()
    assert 5.0 < mask.roni_percent < 60.0 and 30.0 < mask.roi_coverage_percent < 90.0
    assert mask.margin_px == round(0.02 * phantom.pixels.shape[1])
    assert np.array_equal(mask.positions(), np.flatnonzero(mask.roni))


def test_mask_is_identical_after_any_lsb_change(phantom, rng) -> None:
    randomized = (phantom.pixels & 0xFE) | rng.integers(0, 2, phantom.pixels.shape, dtype=np.uint8)
    for mode in MaskMode:
        before = build_mask(phantom.pixels, 8, mode)
        after = build_mask(randomized, 8, mode)
        assert np.array_equal(before.roni, after.roni) and np.array_equal(before.roi, after.roi)
        assert before.body_threshold == after.body_threshold

    sixteen = synthetic_chest_phantom_16bit(256, seed=7)
    assert np.array_equal(anatomical_mask(sixteen, 12).roni, anatomical_mask(sixteen ^ 1, 12).roni)


def test_lateral_lung_leak_stays_protected() -> None:
    leaky = synthetic_chest_phantom(256, seed=11, lateral_leak=True)
    mask = anatomical_mask(leaky.pixels, 8)

    assert not (leaky.lung_mask & mask.roni).any()
    assert not (leaky.lung_mask & ~mask.roi).any()


def test_dark_threshold_baseline_selects_lung_fields(phantom) -> None:
    naive = dark_threshold_mask(phantom.pixels, 8)
    lung_share = (naive.roni & phantom.lung_mask).sum() / phantom.lung_mask.sum()

    assert naive.mode == MaskMode.DARK_THRESHOLD
    assert lung_share > 0.5, "the naive dark-area RONI lands on the radiolucent lungs"
    assert np.array_equal(naive.roi, ~naive.roni)


def test_whole_image_baseline_and_dispatch(phantom) -> None:
    whole = whole_image_mask(phantom.pixels)
    assert whole.roni.all() and not whole.roi.any() and whole.roni_percent == 100.0
    assert build_mask(phantom.pixels, 8, MaskMode.WHOLE_IMAGE).roni.all()
    with pytest.raises(ImageValidationError):
        build_mask(phantom.pixels, 8, 7)  # type: ignore[arg-type]


def test_image_without_body_has_no_roni() -> None:
    for value in (0, 90, 255):
        mask = anatomical_mask(np.full((64, 64), value, dtype=np.uint8), 8)
        assert not mask.roni.any() and mask.roni_pixel_count == 0


def test_monochrome1_gives_the_same_anatomy_as_monochrome2(phantom) -> None:
    normal = anatomical_mask(phantom.pixels & 0xFE, 8)
    inverted = anatomical_mask(255 - (phantom.pixels & 0xFE), 8, inverted=True)

    assert np.array_equal(normal.roi, inverted.roi)
    assert np.array_equal(normal.roni, inverted.roni)


def test_sixteen_bit_mask_matches_its_eight_bit_source() -> None:
    eight = synthetic_chest_phantom(256, seed=7).pixels
    sixteen = synthetic_chest_phantom_16bit(256, seed=7, bits_stored=12)
    from_eight = anatomical_mask(eight, 8)
    from_sixteen = anatomical_mask(sixteen, 12)

    agreement = (from_eight.roi == from_sixteen.roi).mean()
    assert agreement > 0.995
    assert not (synthetic_chest_phantom(256, seed=7).lung_mask & from_sixteen.roni).any()
