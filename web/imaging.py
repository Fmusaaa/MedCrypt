"""Display-only PNG previews for the web UI (never used for metrics or files)."""

from __future__ import annotations

import base64
import io
import math

import numpy as np
from PIL import Image

from components.image_preview import difference_map, mask_overlay, to_display
from core.roi import RoiMask
from services.image_service import MedicalImage

PREVIEW_MAX_SIDE = 1_024


def _factor(shape: tuple[int, ...]) -> int:
    return max(1, math.ceil(max(shape[0], shape[1]) / PREVIEW_MAX_SIDE))


def _png_b64(array: np.ndarray) -> str:
    buffer = io.BytesIO()
    Image.fromarray(np.ascontiguousarray(array)).save(buffer, format="PNG", optimize=False)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def _reduce(array: np.ndarray, factor: int) -> np.ndarray:
    if factor == 1:
        return array
    return np.asarray(Image.fromarray(np.ascontiguousarray(array)).reduce(factor))


def _block_max(binary: np.ndarray, factor: int) -> np.ndarray:
    """Down-sample a change map so that a single changed pixel stays visible."""

    if factor == 1:
        return binary
    height, width = binary.shape
    padded = np.zeros((math.ceil(height / factor) * factor, math.ceil(width / factor) * factor), binary.dtype)
    padded[:height, :width] = binary
    return padded.reshape(padded.shape[0] // factor, factor, padded.shape[1] // factor, factor).max(axis=(1, 3))


def preview(image: MedicalImage) -> str:
    return _png_b64(_reduce(to_display(image), _factor(image.pixels.shape)))


def overlay(image: MedicalImage, mask: RoiMask) -> str:
    return _png_b64(_reduce(mask_overlay(image, mask), _factor(image.pixels.shape)))


def difference(original: MedicalImage, stego: MedicalImage) -> str:
    return _png_b64(_block_max(difference_map(original, stego), _factor(original.pixels.shape)))
