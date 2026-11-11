from __future__ import annotations

import numpy as np

from services.demo_service import synthetic_chest_phantom, synthetic_chest_phantom_16bit
from services.encode_service import inspect_capacity
from services.image_service import MedicalImage


def test_chest_phantom_is_deterministic_and_has_usable_roni() -> None:
    first = synthetic_chest_phantom(512, seed=3)
    second = synthetic_chest_phantom(512, seed=3)
    other = synthetic_chest_phantom(512, seed=4)
    preview = inspect_capacity(MedicalImage(first.pixels))

    assert first.pixels.shape == (512, 512) and first.pixels.dtype == np.uint8
    assert np.array_equal(first.pixels, second.pixels)
    assert not np.array_equal(first.pixels, other.pixels)
    assert preview.body_capacity_bytes > 4096
    assert first.nodule_bbox is not None and first.lung_mask.any()
    assert synthetic_chest_phantom(512, seed=3, nodule=False).nodule_bbox is None


def test_sixteen_bit_phantom_keeps_the_eight_bit_structure() -> None:
    eight = synthetic_chest_phantom(256, seed=2).pixels
    twelve = synthetic_chest_phantom_16bit(256, seed=2, bits_stored=12)

    assert twelve.dtype == np.uint16 and int(twelve.max()) < 4096
    assert np.array_equal((twelve >> 4).astype(np.uint8), eight)
