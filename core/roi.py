"""Deterministic ROI/RONI masks computed from the upper bits of a radiograph.

The anatomical mask treats the whole body silhouette of a chest radiograph —
lungs, mediastinum, pleura and thoracic bones — as the protected region of
interest (ROI). Only direct-exposure air outside the body, away from R/L
markers, is a region of non-interest (RONI) that may carry payload bits.

Every operation here is exact integer or boolean arithmetic on pixels whose
least-significant bit has been cleared, so the sender and the receiver derive
an identical mask from the cover and from the stego image.

The mask is a *candidate*: it is not a clinical segmentation and must be
visually reviewed before encoding.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum

import numpy as np
from scipy import ndimage

from config import MARKER_MARGIN_FRACTION, ROI_MARGIN_FRACTION
from core.errors import ImageValidationError

_EIGHT_CONNECTED = np.ones((3, 3), dtype=bool)


class MaskMode(IntEnum):
    """Mask families; only ``ANATOMY`` is offered by the application UI.

    ``WHOLE_IMAGE`` and ``DARK_THRESHOLD`` exist solely as the experimental
    baselines (configurations A–C) that the evaluation protocol compares
    against the anatomical mask.
    """

    ANATOMY = 0
    WHOLE_IMAGE = 1
    DARK_THRESHOLD = 2


@dataclass(frozen=True, slots=True)
class RoiMask:
    """Boolean maps of one image; ``roni`` is the only embeddable region."""

    roni: np.ndarray
    roi: np.ndarray
    marker: np.ndarray
    mode: MaskMode
    body_threshold: int
    background_threshold: int
    margin_px: int

    @property
    def total_pixels(self) -> int:
        return int(self.roni.size)

    @property
    def roni_pixel_count(self) -> int:
        return int(np.count_nonzero(self.roni))

    @property
    def roi_coverage_percent(self) -> float:
        return 100.0 * float(np.count_nonzero(self.roi)) / self.total_pixels

    @property
    def roni_percent(self) -> float:
        return 100.0 * self.roni_pixel_count / self.total_pixels

    def positions(self) -> np.ndarray:
        """Flat RONI pixel indices in raster (row-major) order."""

        return np.flatnonzero(self.roni.reshape(-1))


def canonical_gray(pixels: np.ndarray, bits_stored: int, inverted: bool = False) -> np.ndarray:
    """Map the upper bits of an 8/16-bit image to an 8-bit thresholding image.

    Bit 0 is cleared first, so the result does not depend on any embedded
    bit. ``inverted`` handles MONOCHROME1 data, where air is stored bright.
    """

    if pixels.ndim != 2 or pixels.dtype not in (np.uint8, np.uint16):
        raise ImageValidationError("Mask membutuhkan citra grayscale 2-D 8/16-bit.")
    if not 8 <= bits_stored <= pixels.dtype.itemsize * 8:
        raise ImageValidationError("Bits Stored tidak sesuai dengan tipe piksel.")
    upper = pixels.astype(np.uint32) & 0xFFFFFFFE
    if inverted:
        upper = ((1 << bits_stored) - 1) - upper
    return (upper >> (bits_stored - 8)).astype(np.uint8)


def otsu_threshold(gray: np.ndarray) -> int:
    """Exact-integer Otsu threshold; foreground is ``gray > threshold``.

    Between-class variances are compared as integer fractions, so the result
    is identical on every platform. Ties resolve to the lowest level, and an
    image with a single populated level returns that level.
    """

    histogram = np.bincount(gray.reshape(-1), minlength=256)[:256].tolist()
    total = sum(histogram)
    if total == 0:
        raise ImageValidationError("Tidak dapat menghitung threshold citra kosong.")
    weighted_total = sum(level * count for level, count in enumerate(histogram))
    populated = [level for level, count in enumerate(histogram) if count]
    if len(populated) == 1:
        return populated[0]

    best_level, best_numerator, best_denominator = populated[0], 0, 1
    weight, weighted = 0, 0
    for level in range(256):
        weight += histogram[level]
        weighted += level * histogram[level]
        if weight == 0:
            continue
        if weight == total:
            break
        numerator = (weighted_total * weight - weighted * total) ** 2
        denominator = weight * (total - weight)
        if numerator * best_denominator > best_numerator * denominator:
            best_level, best_numerator, best_denominator = level, numerator, denominator
    return best_level


def _dilate(mask: np.ndarray, radius: int) -> np.ndarray:
    """Dilate by a ``(2r+1)``-square structuring element (exact, separable)."""

    if radius <= 0:
        return mask.copy()
    size = 2 * radius + 1
    grown = ndimage.maximum_filter1d(mask.view(np.uint8), size=size, axis=0, mode="constant", cval=0)
    grown = ndimage.maximum_filter1d(grown, size=size, axis=1, mode="constant", cval=0)
    return grown.astype(bool)


def _span_closure(body: np.ndarray) -> np.ndarray:
    """Fill each row and each column between its first and last body pixel.

    Lung fields are bounded above by the shoulder girdle and below by the
    diaphragm, so this keeps them inside the ROI even when a dark lateral
    chest wall lets a lung "leak" to the outside air and defeats hole filling.
    """

    closed = body.copy()
    for axis in (0, 1):
        view = body if axis == 1 else body.T
        occupied = view.any(axis=1)
        length = view.shape[1]
        first = view.argmax(axis=1)
        last = length - 1 - view[:, ::-1].argmax(axis=1)
        index = np.arange(length)
        span = (index >= first[:, None]) & (index <= last[:, None]) & occupied[:, None]
        closed |= span if axis == 1 else span.T
    return closed


def _margin(width: int, fraction: float, minimum: int) -> int:
    return max(minimum, int(round(width * fraction)))


def anatomical_mask(pixels: np.ndarray, bits_stored: int, inverted: bool = False) -> RoiMask:
    """Body-silhouette ROI and outside-air RONI for a chest radiograph.

    1. Clear bit 0 and reduce to 8 bits.
    2. Otsu threshold; the largest 8-connected bright component is the body.
    3. Fill holes so radiolucent lungs become part of the body.
    4. Row/column span closure against lateral lung leakage.
    5. Dilate by ~2 % of the image width to protect pleura and rib edges.
    6. Every other bright component (R/L marker, labels, detached limbs) is
       dilated and excluded.
    7. RONI = outside ROI, outside markers, and at or below the background
       threshold — a second Otsu split of the dark class that separates
       direct-exposure air from lung-like intensities.
    """

    gray = canonical_gray(pixels, bits_stored, inverted)
    body_threshold = otsu_threshold(gray)
    foreground = gray > body_threshold
    empty = np.zeros(gray.shape, dtype=bool)
    margin = _margin(gray.shape[1], ROI_MARGIN_FRACTION, 1)

    labels, count = ndimage.label(foreground, structure=_EIGHT_CONNECTED)
    if count == 0:
        # No body silhouette was found, so nothing can be declared safe.
        return RoiMask(empty, empty.copy(), empty.copy(), MaskMode.ANATOMY, body_threshold, body_threshold, margin)

    sizes = np.bincount(labels.reshape(-1))
    sizes[0] = 0
    body = labels == int(sizes.argmax())
    # The body is 8-connected, so the outside is flooded 4-connected (the
    # SciPy default): a gap that is only diagonal does not open a hole.
    body = ndimage.binary_fill_holes(body)
    body = _span_closure(body)
    roi = _dilate(body, margin)

    detached = foreground & ~body
    marker = _dilate(detached, _margin(gray.shape[1], MARKER_MARGIN_FRACTION, 2)) & ~roi

    dark = gray[gray <= body_threshold]
    background_threshold = otsu_threshold(dark) if dark.size else body_threshold
    roni = ~roi & ~marker & (gray <= background_threshold)
    return RoiMask(roni, roi, marker, MaskMode.ANATOMY, body_threshold, background_threshold, margin)


def dark_threshold_mask(pixels: np.ndarray, bits_stored: int, inverted: bool = False) -> RoiMask:
    """Naive baseline (configuration C): every Otsu-dark pixel is "RONI".

    On a chest radiograph this selects the radiolucent lung fields, which is
    exactly the failure the anatomical mask is designed to avoid.
    """

    gray = canonical_gray(pixels, bits_stored, inverted)
    threshold = otsu_threshold(gray)
    roni = gray <= threshold
    return RoiMask(
        roni, ~roni, np.zeros(gray.shape, dtype=bool), MaskMode.DARK_THRESHOLD, threshold, threshold, 0
    )


def whole_image_mask(pixels: np.ndarray) -> RoiMask:
    """Baseline (configurations A and B): every pixel is embeddable."""

    if pixels.ndim != 2:
        raise ImageValidationError("Mask membutuhkan citra grayscale 2-D.")
    roni = np.ones(pixels.shape, dtype=bool)
    empty = np.zeros(pixels.shape, dtype=bool)
    return RoiMask(roni, empty, empty.copy(), MaskMode.WHOLE_IMAGE, 0, 0, 0)


def build_mask(
    pixels: np.ndarray, bits_stored: int, mode: MaskMode, inverted: bool = False
) -> RoiMask:
    """Dispatch to the mask family identified by ``mode``."""

    if mode == MaskMode.ANATOMY:
        return anatomical_mask(pixels, bits_stored, inverted)
    if mode == MaskMode.DARK_THRESHOLD:
        return dark_threshold_mask(pixels, bits_stored, inverted)
    if mode == MaskMode.WHOLE_IMAGE:
        return whole_image_mask(pixels)
    raise ImageValidationError("Mode mask tidak dikenal.")
