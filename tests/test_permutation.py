from __future__ import annotations

import numpy as np
import pytest

from core.errors import InsufficientCapacityError
from core.permutation import HMACCounterCSPRNG, fisher_yates_select


def test_keyed_fisher_yates_is_deterministic_unique_and_key_sensitive() -> None:
    positions = np.arange(5_000, dtype=np.int64)
    first = fisher_yates_select(positions, 500, b"a" * 32)
    repeated = fisher_yates_select(positions, 500, b"a" * 32)
    changed_key = fisher_yates_select(positions, 500, b"b" * 32)

    assert np.array_equal(first, repeated)
    assert not np.array_equal(first, changed_key)
    assert len(np.unique(first)) == 500
    assert set(first).issubset(set(positions))


def test_fisher_yates_rejects_impossible_selection() -> None:
    with pytest.raises(InsufficientCapacityError):
        fisher_yates_select(np.arange(8), 9, b"a" * 32)


def test_sparse_selection_matches_full_fisher_yates_prefix() -> None:
    candidates = np.arange(128, dtype=np.int64)
    key = b"c" * 32
    expected_pool = list(candidates)
    expected: list[int] = []
    reference_rng = HMACCounterCSPRNG(key)
    for _ in range(32):
        picked_slot = reference_rng.randbelow(len(expected_pool))
        expected.append(expected_pool[picked_slot])
        expected_pool[picked_slot] = expected_pool[-1]
        expected_pool.pop()

    selected = fisher_yates_select(candidates, 32, key)
    assert np.array_equal(selected, np.asarray(expected, dtype=np.int64))
    assert len(np.unique(selected)) == 32
