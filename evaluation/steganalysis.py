"""Classical LSB steganalysis used as measurement tools, not security proofs.

* Chi-square attack — Westfeld & Pfitzmann, "Attacks on Steganographic
  Systems" (1999): LSB replacement equalizes each pair of values (2k, 2k+1).
* RS analysis — Fridrich, Goljan & Du, "Reliable Detection of LSB
  Steganography in Color and Grayscale Images" (2001): estimates the embedded
  message length from regular/singular pixel-group statistics.

A low score here does not prove that an image is undetectable by modern
steganalysers.
"""

from __future__ import annotations

from dataclasses import dataclass
import math

import numpy as np
from scipy import stats

_MIN_EXPECTED = 5.0
PREFIX_FRACTIONS: tuple[float, ...] = (0.01, 0.02) + tuple(round(0.05 * step, 2) for step in range(1, 21))


@dataclass(frozen=True, slots=True)
class ChiSquareResult:
    """``p_embedding`` near 1 means the pair histogram looks fully embedded."""

    statistic: float
    degrees_of_freedom: int
    p_embedding: float


def chi_square_attack(pixels: np.ndarray, fraction: float = 1.0) -> ChiSquareResult:
    """Chi-square pairs-of-values test on the first ``fraction`` of raster samples."""

    if not 0.0 < fraction <= 1.0:
        raise ValueError("Fraksi harus berada pada (0, 1].")
    samples = np.ascontiguousarray(pixels).reshape(-1)
    samples = samples[: max(1, int(round(samples.size * fraction)))]
    levels = int(np.iinfo(samples.dtype).max) + 1
    histogram = np.bincount(samples, minlength=levels).astype(np.float64)
    even, odd = histogram[0::2], histogram[1::2]
    expected = (even + odd) / 2.0
    valid = expected >= _MIN_EXPECTED
    degrees = int(valid.sum()) - 1
    if degrees < 1:
        # Fewer than two populated pairs: the test is undefined, so it gives
        # no evidence of embedding.
        return ChiSquareResult(0.0, max(degrees, 0), 0.0)
    statistic = float(np.sum((even[valid] - expected[valid]) ** 2 / expected[valid]))
    return ChiSquareResult(statistic, degrees, float(stats.chi2.sf(statistic, degrees)))


def chi_square_max_prefix(pixels: np.ndarray) -> float:
    """Largest embedding probability over growing raster prefixes.

    Scanning prefixes is the classical way to expose *sequential* embedding,
    which fills the first rows of an image completely.
    """

    return max(chi_square_attack(pixels, fraction).p_embedding for fraction in PREFIX_FRACTIONS)


@dataclass(frozen=True, slots=True)
class RSResult:
    """RS statistics of one image.

    ``estimated_rate`` is the estimated fraction of pixels carrying payload;
    it is numerically unstable close to 100 % embedding. ``asymmetry`` is the
    underlying detection statistic ``(R-M - S-M) - (RM - SM)``: about zero
    for a cover image and growing monotonically with the embedding rate.
    """

    estimated_rate: float
    asymmetry: float
    regular: float
    singular: float
    regular_negative: float
    singular_negative: float
    groups: int


def _smoothness(groups: np.ndarray) -> np.ndarray:
    return np.abs(np.diff(groups, axis=1)).sum(axis=1)


def _regular_singular(groups: np.ndarray, mask: np.ndarray) -> tuple[float, float, float, float]:
    baseline = _smoothness(groups)
    positive = np.where(mask == 1, groups ^ 1, groups)
    # F_{-1}(x) = F_1(x + 1) - 1 swaps 2k-1 <-> 2k.
    negative = np.where(mask == 1, ((groups + 1) ^ 1) - 1, groups)
    flipped_positive = _smoothness(positive)
    flipped_negative = _smoothness(negative)
    count = float(groups.shape[0])
    return (
        float(np.count_nonzero(flipped_positive > baseline)) / count,
        float(np.count_nonzero(flipped_positive < baseline)) / count,
        float(np.count_nonzero(flipped_negative > baseline)) / count,
        float(np.count_nonzero(flipped_negative < baseline)) / count,
    )


def rs_analysis(pixels: np.ndarray, mask: tuple[int, ...] = (0, 1, 1, 0)) -> RSResult:
    """Estimate the LSB embedding rate with the RS dual-statistics method."""

    if pixels.ndim != 2:
        raise ValueError("Analisis RS membutuhkan citra grayscale 2-D.")
    size = len(mask)
    usable = pixels.shape[1] - pixels.shape[1] % size
    if usable < size:
        raise ValueError("Citra terlalu sempit untuk analisis RS.")
    groups = pixels[:, :usable].astype(np.int64).reshape(-1, size)
    flip_mask = np.asarray(mask, dtype=np.int64)

    r0, s0, rn0, sn0 = _regular_singular(groups, flip_mask)
    r1, s1, rn1, sn1 = _regular_singular(groups ^ 1, flip_mask)
    d0, dn0, d1, dn1 = r0 - s0, rn0 - sn0, r1 - s1, rn1 - sn1

    a = 2.0 * (d1 + d0)
    b = dn0 - dn1 - d1 - 3.0 * d0
    c = d0 - dn0
    if abs(a) < 1e-12:
        root = -c / b if abs(b) > 1e-12 else 0.0
    else:
        discriminant = b * b - 4.0 * a * c
        if discriminant < 0:
            root = -b / (2.0 * a)
        else:
            square = math.sqrt(discriminant)
            first, second = (-b + square) / (2.0 * a), (-b - square) / (2.0 * a)
            root = first if abs(first) <= abs(second) else second
    estimate = 0.0 if abs(root - 0.5) < 1e-12 else root / (root - 0.5)
    return RSResult(float(estimate), float(dn0 - d0), r0, s0, rn0, sn0, int(groups.shape[0]))


def roc_auc(cover_scores: np.ndarray, stego_scores: np.ndarray) -> float:
    """Area under the ROC curve of a detector score (Mann–Whitney U).

    0.5 means the score cannot tell cover from stego; 1.0 means it always
    ranks a stego image above a cover image.
    """

    cover = np.asarray(cover_scores, dtype=np.float64)
    stego = np.asarray(stego_scores, dtype=np.float64)
    if cover.size == 0 or stego.size == 0:
        return math.nan
    ranks = stats.rankdata(np.concatenate((cover, stego)))
    stego_rank_sum = float(ranks[cover.size :].sum())
    u_statistic = stego_rank_sum - stego.size * (stego.size + 1) / 2.0
    return u_statistic / (cover.size * stego.size)
