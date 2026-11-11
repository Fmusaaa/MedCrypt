"""Reproducible CSPRNG-driven partial Fisher–Yates selection."""

from __future__ import annotations

import hashlib
import hmac

import numpy as np

from core.errors import InsufficientCapacityError


class HMACCounterCSPRNG:
    """Small deterministic CSPRNG suitable for reproducing a permutation.

    It deliberately does not use Python's ``random`` module. A fresh instance
    with the same key returns the same stream, which lets encoding and decoding
    reproduce a Fisher–Yates permutation without serializing positions.
    """

    def __init__(self, key: bytes) -> None:
        if len(key) < 16:
            raise ValueError("Permutation key is unexpectedly short.")
        self._key = key
        self._counter = 0
        self._buffer = bytearray()

    def _read(self, length: int) -> bytes:
        while len(self._buffer) < length:
            if self._counter >= 2**64:
                raise RuntimeError("CSPRNG counter exhausted.")
            block = hmac.new(
                self._key,
                b"MedCrypt/fisher-yates/v2" + self._counter.to_bytes(8, "big"),
                hashlib.sha256,
            ).digest()
            self._counter += 1
            self._buffer.extend(block)
        output = bytes(self._buffer[:length])
        del self._buffer[:length]
        return output

    def randbelow(self, upper_bound: int) -> int:
        if upper_bound <= 0:
            raise ValueError("upper_bound must be positive.")
        bound = 1 << 64
        limit = bound - (bound % upper_bound)
        while True:
            value = int.from_bytes(self._read(8), "big")
            if value < limit:
                return value % upper_bound


def fisher_yates_select(
    candidate_positions: np.ndarray, count: int, permutation_key: bytes
) -> np.ndarray:
    """Select the first ``count`` positions of a CSPRNG Fisher–Yates shuffle."""

    if count < 0:
        raise ValueError("Selection count must not be negative.")
    if count > candidate_positions.size:
        raise InsufficientCapacityError("RONI tidak memiliki kapasitas penyisipan yang cukup.")
    candidates = np.asarray(candidate_positions, dtype=np.int64)
    rng = HMACCounterCSPRNG(permutation_key)
    selected = np.empty(count, dtype=np.int64)
    # ``remaining`` is a sparse representation of a shrinking Fisher–Yates
    # pool. It stores only slots that have been swapped, avoiding a full copy
    # of every candidate component near the image limit.
    remaining: dict[int, int] = {}
    for index in range(count):
        pool_size = candidates.size - index
        picked_slot = rng.randbelow(pool_size)
        last_slot = pool_size - 1
        picked_value = remaining.get(picked_slot, picked_slot)
        last_value = remaining.get(last_slot, last_slot)
        # Move the current final pool member into the consumed slot, then
        # shrink the pool. The selected value cannot occur again.
        if picked_slot != last_slot:
            remaining[picked_slot] = last_value
        remaining.pop(last_slot, None)
        selected[index] = candidates[picked_value]
    return selected
