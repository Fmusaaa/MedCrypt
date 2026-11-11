from __future__ import annotations

import numpy as np
import pytest

from core.errors import InsufficientCapacityError
from core.hashing import image_fingerprint
from core.steganography import capacity_bytes, embed_bytes, extract_bytes


@pytest.mark.parametrize("dtype,maximum", [(np.uint8, 255), (np.uint16, 4095)])
def test_lsb_one_round_trip_changes_only_bit_zero(dtype, maximum) -> None:
    rng = np.random.default_rng(3)
    samples = rng.integers(0, maximum + 1, 512, dtype=dtype)
    payload = b"MedCrypt v2"
    positions = rng.permutation(samples.size)[: len(payload) * 8]

    embedded = embed_bytes(samples, positions, payload)

    assert embedded.dtype == dtype
    assert extract_bytes(embedded, positions, len(payload)) == payload
    assert np.array_equal(embedded >> 1, samples >> 1), "upper bits must be untouched"
    assert np.abs(embedded.astype(np.int32) - samples.astype(np.int32)).max() <= 1
    untouched = np.setdiff1d(np.arange(samples.size), positions)
    assert np.array_equal(embedded[untouched], samples[untouched])


def test_bit_order_is_msb_first() -> None:
    embedded = embed_bytes(np.zeros(8, dtype=np.uint8), np.arange(8), b"\x80")
    assert embedded.tolist() == [1, 0, 0, 0, 0, 0, 0, 0]


def test_capacity_formula_subtracts_the_304_bit_header() -> None:
    assert capacity_bytes(304) == 0
    assert capacity_bytes(304 + 8 * 1024) == 1024
    assert capacity_bytes(304 + 15) == 1
    assert capacity_bytes(100) == 0
    with pytest.raises(ValueError):
        capacity_bytes(-1)


def test_embedding_rejects_bad_positions() -> None:
    samples = np.zeros(16, dtype=np.uint8)
    with pytest.raises((InsufficientCapacityError, ValueError)):
        embed_bytes(samples, np.arange(8), b"terlalu-panjang")
    with pytest.raises(ValueError):
        embed_bytes(samples, np.array([0, 1, 2, 3, 4, 5, 6, 6]), b"x")
    with pytest.raises(ValueError):
        embed_bytes(samples, np.arange(9, 17), b"x")
    with pytest.raises(ValueError):
        extract_bytes(samples.astype(np.float32), np.arange(8), 1)


def _fingerprint(pixels: np.ndarray, positions: np.ndarray, **overrides) -> bytes:
    arguments = dict(bits_stored=8, inverted=False, header_bytes=b"h" * 38, embedding_positions=positions)
    arguments.update(overrides)
    return image_fingerprint(pixels, **arguments)


def test_fingerprint_ignores_only_the_embedding_lsbs() -> None:
    rng = np.random.default_rng(4)
    pixels = rng.integers(0, 256, (32, 32), dtype=np.uint8)
    positions = np.arange(100, 200)
    baseline = _fingerprint(pixels, positions)

    embedded = pixels.copy().reshape(-1)
    embedded[positions] ^= 1
    assert _fingerprint(embedded.reshape(32, 32), positions) == baseline

    for index, bit in ((99, 1), (200, 1), (150, 2), (0, 0x80)):
        changed = pixels.copy().reshape(-1)
        changed[index] ^= bit
        assert _fingerprint(changed.reshape(32, 32), positions) != baseline


def test_fingerprint_binds_header_shape_depth_and_polarity() -> None:
    pixels = np.arange(1024, dtype=np.uint16).reshape(32, 32)
    positions = np.arange(10)
    baseline = _fingerprint(pixels, positions, bits_stored=12)

    assert len(baseline) == 32
    assert _fingerprint(pixels, positions, bits_stored=12, header_bytes=b"i" * 38) != baseline
    assert _fingerprint(pixels, positions, bits_stored=16) != baseline
    assert _fingerprint(pixels, positions, bits_stored=12, inverted=True) != baseline
    assert _fingerprint(pixels.reshape(16, 64), positions, bits_stored=12) != baseline
    assert _fingerprint(pixels, np.arange(12), bits_stored=12) != baseline  # pixel 11 is odd
    with pytest.raises(ValueError):
        _fingerprint(pixels, positions, header_bytes=b"pendek")
