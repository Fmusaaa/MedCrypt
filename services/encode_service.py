"""Safe orchestration of MedCrypt's encrypt-then-embed workflow."""

from __future__ import annotations

from dataclasses import dataclass
import secrets
import time
from collections.abc import Mapping
from typing import Any

import numpy as np

from config import GCM_TAG_BYTES, HEADER_BITS, MAX_BODY_BYTES, SALT_BYTES
from core.encryption import encrypt, generate_nonce
from core.errors import InsufficientCapacityError, MaskApprovalRequiredError
from core.hashing import image_fingerprint
from core.key_derivation import (
    PROFILE_STANDARD,
    KDFProfile,
    derive_master_key,
    derive_protocol_keys,
    validate_new_password,
)
from core.payload import PublicHeader, serialize_document, utc_timestamp, validate_expertise
from core.permutation import fisher_yates_select
from core.roi import MaskMode, RoiMask, build_mask
from core.steganography import capacity_bytes, embed_bytes
from services.image_service import MedicalImage, validate_medical_image


@dataclass(frozen=True, slots=True)
class EmbeddingConfig:
    """Where and in which order payload bits are placed.

    The application always uses :data:`CONFIG_D`. Configurations A–C are the
    experimental baselines of the evaluation protocol.
    """

    mask_mode: MaskMode = MaskMode.ANATOMY
    keyed_positions: bool = True
    kdf_profile: KDFProfile = PROFILE_STANDARD
    code: str = "D"


CONFIG_A = EmbeddingConfig(MaskMode.WHOLE_IMAGE, False, code="A")
CONFIG_B = EmbeddingConfig(MaskMode.WHOLE_IMAGE, True, code="B")
CONFIG_C = EmbeddingConfig(MaskMode.DARK_THRESHOLD, True, code="C")
CONFIG_D = EmbeddingConfig(MaskMode.ANATOMY, True, code="D")


@dataclass(frozen=True, slots=True)
class CapacityPreview:
    mask: RoiMask
    roni_pixels: int
    body_capacity_bytes: int

    @property
    def max_plaintext_bytes(self) -> int:
        return max(0, self.body_capacity_bytes - GCM_TAG_BYTES)


@dataclass(frozen=True, slots=True)
class EmbedOutcome:
    """Result of embedding one already-serialized plaintext."""

    stego: MedicalImage
    mask: RoiMask
    header: PublicHeader
    body_bytes: int
    body_capacity_bytes: int
    embedding_positions: np.ndarray
    kdf_seconds: float
    processing_seconds: float


@dataclass(frozen=True, slots=True)
class EncodeResult:
    stego: MedicalImage
    mask: RoiMask
    body_bytes: int
    body_capacity_bytes: int
    document_bytes: int
    embedding_positions: np.ndarray
    kdf_seconds: float
    processing_seconds: float


def inspect_capacity(image: MedicalImage, mask_mode: MaskMode = MaskMode.ANATOMY) -> CapacityPreview:
    """Compute the reviewable mask and the body capacity ``(RONI - 304) // 8``."""

    validate_medical_image(image)
    mask = build_mask(image.pixels, image.bits_stored, mask_mode, image.inverted)
    roni_pixels = mask.roni_pixel_count
    return CapacityPreview(mask, roni_pixels, capacity_bytes(roni_pixels))


def embed_plaintext(
    image: MedicalImage,
    plaintext: bytes,
    password: str,
    *,
    mask_approved: bool,
    config: EmbeddingConfig = CONFIG_D,
) -> EmbedOutcome:
    """Encrypt ``plaintext`` with AES-256-GCM and embed it with LSB-1.

    The public header goes to the first 304 RONI pixels in raster order; the
    encrypted body goes to keyed Fisher–Yates positions among the remaining
    RONI pixels (or raster order for the sequential baseline).
    """

    if not mask_approved:
        raise MaskApprovalRequiredError(
            "Periksa dan setujui mask ROI/RONI terlebih dahulu sebelum menyisipkan."
        )
    validate_medical_image(image)
    validate_new_password(password)
    started = time.perf_counter()

    preview = inspect_capacity(image, config.mask_mode)
    candidates = preview.mask.positions()
    body_length = len(plaintext) + GCM_TAG_BYTES
    if candidates.size < HEADER_BITS or body_length > preview.body_capacity_bytes:
        raise InsufficientCapacityError(
            f"Kapasitas RONI tidak cukup: payload terenkripsi membutuhkan {body_length:,} byte, "
            f"sedangkan RONI citra ini hanya menampung {preview.body_capacity_bytes:,} byte. "
            "Citra dengan kolimasi sempit atau tubuh yang memenuhi frame memiliki RONI kecil."
        )
    if body_length > MAX_BODY_BYTES:
        raise InsufficientCapacityError("Payload melebihi batas ukuran protokol MedCrypt.")

    salt = secrets.token_bytes(SALT_BYTES)
    kdf_started = time.perf_counter()
    master_key = derive_master_key(password, salt, config.kdf_profile)
    kdf_seconds = time.perf_counter() - kdf_started
    keys = derive_protocol_keys(master_key)

    header = PublicHeader(
        sixteen_bit=image.pixels.dtype == np.uint16,
        mask_mode=int(config.mask_mode),
        sequential=not config.keyed_positions,
        kdf_profile_id=config.kdf_profile.profile_id,
        inverted=image.inverted,
        salt=salt,
        nonce=generate_nonce(),
        body_length=body_length,
    )
    header_bytes = header.to_bytes()
    header_positions = candidates[:HEADER_BITS]
    body_candidates = candidates[HEADER_BITS:]
    body_bits = body_length * 8
    if config.keyed_positions:
        body_positions = fisher_yates_select(body_candidates, body_bits, keys.permutation)
    else:
        body_positions = body_candidates[:body_bits]
    positions = np.concatenate((header_positions, body_positions))

    aad = image_fingerprint(
        image.pixels,
        bits_stored=image.bits_stored,
        inverted=image.inverted,
        header_bytes=header_bytes,
        embedding_positions=positions,
    )
    body = encrypt(plaintext, keys.aead, header.nonce, aad)
    if len(body) != body_length:
        raise RuntimeError("AES-GCM menghasilkan panjang body yang tidak terduga.")

    samples = np.ascontiguousarray(image.pixels).reshape(-1)
    samples = embed_bytes(samples, header_positions, header_bytes)
    samples = embed_bytes(samples, body_positions, body)
    stego = image.with_pixels(samples.reshape(image.pixels.shape))
    elapsed = time.perf_counter() - started
    return EmbedOutcome(
        stego=stego,
        mask=preview.mask,
        header=header,
        body_bytes=body_length,
        body_capacity_bytes=preview.body_capacity_bytes,
        embedding_positions=positions,
        kdf_seconds=kdf_seconds,
        processing_seconds=elapsed - kdf_seconds,
    )


def encode_expertise(
    image: MedicalImage,
    expertise: Mapping[str, Any],
    password: str,
    *,
    mask_approved: bool,
    dicom_identity: Mapping[str, Any] | None = None,
    config: EmbeddingConfig = CONFIG_D,
) -> EncodeResult:
    """Validate, compress, encrypt and embed one radiology expertise record."""

    if not mask_approved:
        raise MaskApprovalRequiredError(
            "Periksa dan setujui mask ROI/RONI terlebih dahulu sebelum menyisipkan."
        )
    document = serialize_document(
        validate_expertise(expertise), created_at=utc_timestamp(), dicom_identity=dicom_identity
    )
    outcome = embed_plaintext(image, document, password, mask_approved=True, config=config)
    return EncodeResult(
        stego=outcome.stego,
        mask=outcome.mask,
        body_bytes=outcome.body_bytes,
        body_capacity_bytes=outcome.body_capacity_bytes,
        document_bytes=len(document),
        embedding_positions=outcome.embedding_positions,
        kdf_seconds=outcome.kdf_seconds,
        processing_seconds=outcome.processing_seconds,
    )
