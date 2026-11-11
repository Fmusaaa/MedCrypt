"""Exact LSB-1 bit embedding and extraction primitives (8- and 16-bit)."""

from __future__ import annotations

import numpy as np

from config import HEADER_BITS
from core.errors import InsufficientCapacityError


def capacity_bytes(roni_pixel_count: int) -> int:
    """Encrypted-body capacity in bytes: ``(RONI pixels - 304) // 8``."""

    if roni_pixel_count < 0:
        raise ValueError("Jumlah piksel tidak boleh negatif.")
    return max(0, roni_pixel_count - HEADER_BITS) // 8


def _validate(samples: np.ndarray, positions: np.ndarray, bit_count: int) -> np.ndarray:
    if samples.ndim != 1 or samples.dtype not in (np.uint8, np.uint16):
        raise ValueError("LSB-1 bekerja pada larik sampel datar 8/16-bit.")
    normalized = np.asarray(positions, dtype=np.int64)
    if normalized.size != bit_count:
        raise ValueError("Jumlah posisi harus sama dengan jumlah bit.")
    if normalized.size and (normalized.min() < 0 or normalized.max() >= samples.size):
        raise ValueError("Posisi penyisipan berada di luar citra.")
    if normalized.size != np.unique(normalized).size:
        raise ValueError("Posisi penyisipan harus unik.")
    return normalized


def embed_bytes(samples: np.ndarray, positions: np.ndarray, payload: bytes) -> np.ndarray:
    """Return a copy where bit 0 of each position carries one payload bit.

    Bits are written MSB-first per byte. Only bit 0 is ever modified, so every
    touched sample changes by at most one intensity level.
    """

    bits = np.unpackbits(np.frombuffer(payload, dtype=np.uint8))
    if bits.size > samples.size:
        raise InsufficientCapacityError("Payload melebihi kapasitas penyisipan.")
    normalized = _validate(samples, positions, bits.size)
    output = samples.copy()
    keep_upper = output.dtype.type(np.iinfo(output.dtype).max - 1)
    output[normalized] = (output[normalized] & keep_upper) | bits.astype(output.dtype)
    return output


def extract_bytes(samples: np.ndarray, positions: np.ndarray, byte_length: int) -> bytes:
    """Read exactly ``byte_length`` bytes from ordered LSB positions."""

    if byte_length < 0:
        raise ValueError("Panjang byte tidak boleh negatif.")
    normalized = _validate(samples, positions, byte_length * 8)
    bits = (samples[normalized] & 1).astype(np.uint8)
    return np.packbits(bits).tobytes()
