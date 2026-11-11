"""Manipulation and fragility attacks for research question RQ4.

Each attack alters a stego image (or the password) and then attempts a normal
decode. The only acceptable outcome is rejection: MedCrypt must never return
data from an image that is not exactly the one that was encoded.
"""

from __future__ import annotations

from dataclasses import dataclass
import io

import numpy as np
from PIL import Image
from scipy import ndimage

from config import HEADER_BITS
from core.errors import MedCryptError
from core.roi import MaskMode
from services.decode_service import extract_plaintext
from services.encode_service import EmbedOutcome
from services.image_service import MedicalImage


@dataclass(frozen=True, slots=True)
class TamperOutcome:
    attack: str
    category: str
    rejected: bool
    detail: str


def _attempt(image: MedicalImage, password: str, mask_mode: MaskMode, expected: bytes) -> tuple[bool, str]:
    try:
        outcome = extract_plaintext(image, password, mask_mode=mask_mode)
    except MedCryptError as error:
        return True, type(error).__name__
    return False, "accepted_original_data" if outcome.plaintext == expected else "accepted_wrong_data"


def _flip_bit(image: MedicalImage, flat_index: int, bit_mask: int = 1) -> MedicalImage:
    pixels = image.pixels.copy()
    pixels.reshape(-1)[flat_index] ^= pixels.dtype.type(bit_mask)
    return image.with_pixels(pixels)


def _jpeg(image: MedicalImage, quality: int) -> MedicalImage:
    buffer = io.BytesIO()
    Image.fromarray(image.pixels).save(buffer, format="JPEG", quality=quality)
    return image.with_pixels(np.asarray(Image.open(io.BytesIO(buffer.getvalue())), dtype=np.uint8).copy())


def _resized(image: MedicalImage, factor: float) -> MedicalImage:
    zoomed = ndimage.zoom(image.pixels.astype(np.float64), factor, order=1)
    return image.with_pixels(np.clip(np.rint(zoomed), 0, image.max_value).astype(image.pixels.dtype))


def _noisy(image: MedicalImage, sigma: float, rng: np.random.Generator) -> MedicalImage:
    noisy = image.pixels.astype(np.float64) + rng.normal(0.0, sigma, image.pixels.shape)
    return image.with_pixels(np.clip(np.rint(noisy), 0, image.max_value).astype(image.pixels.dtype))


def run_tamper_suite(
    encoded: EmbedOutcome,
    plaintext: bytes,
    password: str,
    *,
    rng: np.random.Generator,
    other_cover: MedicalImage | None = None,
) -> list[TamperOutcome]:
    """Run every RQ4 manipulation against one encoded image.

    ``rng`` only chooses which pixel or bit to disturb and draws the noise
    field; it has no role in any cryptographic operation.
    """

    stego = encoded.stego
    mask_mode = MaskMode(encoded.header.mask_mode)
    outcomes: list[TamperOutcome] = []

    def record(attack: str, category: str, image: MedicalImage, candidate_password: str = password) -> None:
        rejected, detail = _attempt(image, candidate_password, mask_mode, plaintext)
        outcomes.append(TamperOutcome(attack, category, rejected, detail))

    record("wrong_password", "manipulation", stego, password + "-salah")

    roi_indices = np.flatnonzero(encoded.mask.roi.reshape(-1))
    if roi_indices.size:
        target = int(rng.choice(roi_indices))
        record("roi_pixel_lsb_flip", "manipulation", _flip_bit(stego, target))
        record("roi_pixel_value_change", "manipulation", _flip_bit(stego, target, 0x10))

    body_positions = encoded.embedding_positions[HEADER_BITS:]
    record("body_bit_flip", "manipulation", _flip_bit(stego, int(rng.choice(body_positions))))
    record(
        "header_bit_flip",
        "manipulation",
        _flip_bit(stego, int(encoded.embedding_positions[int(rng.integers(48, HEADER_BITS))])),
    )
    unused = np.setdiff1d(encoded.mask.positions(), encoded.embedding_positions)
    if unused.size:
        record("unused_roni_lsb_flip", "manipulation", _flip_bit(stego, int(rng.choice(unused))))

    if other_cover is not None and other_cover.pixels.shape == stego.pixels.shape and (
        other_cover.pixels.dtype == stego.pixels.dtype
    ):
        target_cover, name = other_cover, "payload_transplant_other_image"
    else:
        target_cover, name = stego.with_pixels(stego.pixels[:, ::-1].copy()), "payload_transplant_mirrored_image"
    keep_upper = stego.pixels.dtype.type(np.iinfo(stego.pixels.dtype).max - 1)
    transplanted = (target_cover.pixels & keep_upper) | (stego.pixels & stego.pixels.dtype.type(1))
    record(name, "manipulation", target_cover.with_pixels(transplanted))

    if stego.pixels.dtype == np.uint8:
        record("jpeg_q95", "fragility", _jpeg(stego, 95))
        record("jpeg_q75", "fragility", _jpeg(stego, 75))
    record("resize_0.9x", "fragility", _resized(stego, 0.9))
    record("gaussian_noise_sigma1", "fragility", _noisy(stego, 1.0, rng))
    record("crop_1px", "fragility", stego.with_pixels(stego.pixels[1:, 1:].copy()))
    return outcomes
