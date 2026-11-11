"""Image fingerprint used as AES-GCM associated data in MedCrypt v2."""

from __future__ import annotations

import hashlib
import struct

import numpy as np

from config import HEADER_BYTES, MASK_ALGORITHM_VERSION
from core.errors import ImageValidationError

_DOMAIN = b"MedCrypt/image-fingerprint/v2\x00"


def image_fingerprint(
    pixels: np.ndarray,
    *,
    bits_stored: int,
    inverted: bool,
    header_bytes: bytes,
    embedding_positions: np.ndarray,
) -> bytes:
    """Return the 32-byte SHA-256 digest that binds a payload to its image.

    The digest covers the shape, sample depth, photometric polarity, mask
    algorithm version, the 38-byte public header, and **every bit of every
    pixel except the least-significant bit of the exact embedding positions**.
    Those LSBs are the only bits embedding is allowed to change, so the value
    is identical before and after embedding and avoids a hash/payload cycle.

    Used as AES-GCM AAD, it makes decryption fail when any ROI pixel, any
    unused RONI pixel, or the public header changes, or when the encrypted
    body is transplanted into another image.
    """

    if pixels.ndim != 2 or pixels.dtype not in (np.uint8, np.uint16):
        raise ImageValidationError("Sidik jari membutuhkan citra grayscale 8/16-bit.")
    if len(header_bytes) != HEADER_BYTES:
        raise ValueError("Header publik harus tepat 38 byte.")
    canonical = np.ascontiguousarray(pixels).reshape(-1).copy()
    positions = np.asarray(embedding_positions, dtype=np.int64)
    if positions.size:
        if positions.min() < 0 or positions.max() >= canonical.size:
            raise ImageValidationError("Posisi sidik jari berada di luar citra.")
        canonical[positions] &= canonical.dtype.type(np.iinfo(canonical.dtype).max - 1)

    height, width = pixels.shape
    digest = hashlib.sha256()
    digest.update(_DOMAIN)
    digest.update(
        struct.pack(
            ">BIIBBB",
            MASK_ALGORITHM_VERSION,
            height,
            width,
            pixels.dtype.itemsize * 8,
            bits_stored,
            1 if inverted else 0,
        )
    )
    digest.update(header_bytes)
    # Explicit little-endian serialization keeps the digest platform-neutral.
    digest.update(canonical.astype(canonical.dtype.newbyteorder("<"), copy=False).tobytes(order="C"))
    return digest.digest()
