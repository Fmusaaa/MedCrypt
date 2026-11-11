"""Safe orchestration of MedCrypt's extract-and-decrypt workflow."""

from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Any

import numpy as np

from config import HEADER_BITS, HEADER_BYTES
from core.encryption import decrypt
from core.errors import AuthenticationError, UnsupportedPayloadError
from core.hashing import image_fingerprint
from core.key_derivation import derive_master_key, derive_protocol_keys, profile_from_id
from core.payload import PublicHeader, parse_document
from core.permutation import fisher_yates_select
from core.roi import MaskMode, RoiMask, build_mask
from core.steganography import extract_bytes
from services.dicom_io import is_dicom, read_dicom
from services.image_service import MedicalImage, load_image_bytes, validate_medical_image

_NOT_MEDCRYPT = "Tidak ditemukan payload MedCrypt v2 yang valid pada citra ini."
_AUTH_FAILED = (
    "Autentikasi gagal: password salah, atau citra/payload telah berubah. "
    "Tidak ada data yang dipulihkan."
)


@dataclass(frozen=True, slots=True)
class ExtractOutcome:
    plaintext: bytes
    header: PublicHeader
    mask: RoiMask
    kdf_seconds: float
    processing_seconds: float


@dataclass(frozen=True, slots=True)
class DecodeResult:
    expertise: dict[str, Any]
    dicom_identity: dict[str, str]
    created_at: str
    mask: RoiMask
    body_bytes: int
    kdf_seconds: float
    processing_seconds: float


def extract_plaintext(
    image: MedicalImage, password: str, *, mask_mode: MaskMode = MaskMode.ANATOMY
) -> ExtractOutcome:
    """Recompute the mask, read the public header, authenticate and decrypt.

    Raises :class:`UnsupportedPayloadError` when no v2 header is readable and
    :class:`AuthenticationError` — without stating a cause — for a wrong
    password, any changed pixel or header bit, or a transplanted payload.
    """

    validate_medical_image(image)
    started = time.perf_counter()
    mask = build_mask(image.pixels, image.bits_stored, mask_mode, image.inverted)
    candidates = mask.positions()
    if candidates.size < HEADER_BITS:
        raise UnsupportedPayloadError(_NOT_MEDCRYPT)
    samples = np.ascontiguousarray(image.pixels).reshape(-1)
    header_positions = candidates[:HEADER_BITS]
    header_bytes = extract_bytes(samples, header_positions, HEADER_BYTES)
    header = PublicHeader.parse(header_bytes)
    if (
        header.mask_mode != int(mask_mode)
        or header.sixteen_bit != (image.pixels.dtype == np.uint16)
        or header.inverted != image.inverted
    ):
        raise UnsupportedPayloadError(_NOT_MEDCRYPT)
    profile = profile_from_id(header.kdf_profile_id)
    body_candidates = candidates[HEADER_BITS:]
    body_bits = header.body_length * 8
    if body_bits > body_candidates.size:
        # A length that cannot fit is a modified header; treat it like any
        # other authentication failure instead of describing the cause.
        raise AuthenticationError(_AUTH_FAILED)

    kdf_started = time.perf_counter()
    master_key = derive_master_key(password, header.salt, profile)
    kdf_seconds = time.perf_counter() - kdf_started
    keys = derive_protocol_keys(master_key)
    if header.sequential:
        body_positions = body_candidates[:body_bits]
    else:
        body_positions = fisher_yates_select(body_candidates, body_bits, keys.permutation)
    aad = image_fingerprint(
        image.pixels,
        bits_stored=image.bits_stored,
        inverted=image.inverted,
        header_bytes=header_bytes,
        embedding_positions=np.concatenate((header_positions, body_positions)),
    )
    body = extract_bytes(samples, body_positions, header.body_length)
    plaintext = decrypt(body, keys.aead, header.nonce, aad)
    elapsed = time.perf_counter() - started
    return ExtractOutcome(plaintext, header, mask, kdf_seconds, elapsed - kdf_seconds)


def decode_expertise(image: MedicalImage, password: str) -> DecodeResult:
    """Recover and validate the expertise document embedded in ``image``."""

    outcome = extract_plaintext(image, password)
    document = parse_document(outcome.plaintext)
    return DecodeResult(
        expertise=document["expertise"],
        dicom_identity=document["dicom_identity"],
        created_at=document["created_at"],
        mask=outcome.mask,
        body_bytes=outcome.header.body_length,
        kdf_seconds=outcome.kdf_seconds,
        processing_seconds=outcome.processing_seconds,
    )


def load_stego_bytes(data: bytes) -> MedicalImage:
    """Load an uploaded stego file: lossless PNG or uncompressed DICOM only."""

    if is_dicom(data):
        return read_dicom(data).image
    return load_image_bytes(data, require_png=True)


def decode_stego_bytes(data: bytes, password: str) -> DecodeResult:
    """Decode a stego PNG or DICOM file uploaded through the UI."""

    return decode_expertise(load_stego_bytes(data), password)
