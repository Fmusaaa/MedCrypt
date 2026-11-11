from __future__ import annotations

import io

import numpy as np
import pytest
from PIL import Image

from config import HEADER_BITS
from core.errors import (
    AuthenticationError,
    CorruptedPayloadError,
    InsufficientCapacityError,
    MaskApprovalRequiredError,
    MedCryptError,
    UnsupportedPayloadError,
)
from core.roi import MaskMode
from services.decode_service import decode_expertise, decode_stego_bytes, extract_plaintext
from services.demo_service import synthetic_chest_phantom_16bit
from services.encode_service import embed_plaintext, encode_expertise, inspect_capacity
from services.image_service import MedicalImage, load_image_bytes, png_bytes
from tests.conftest import flip


@pytest.fixture
def encoded(cover, expertise, config_d, password):
    return encode_expertise(cover, expertise, password, mask_approved=True, config=config_d)


def test_round_trip_recovers_the_expertise(cover, encoded, expertise, password) -> None:
    decoded = decode_expertise(encoded.stego, password)
    from_png = decode_stego_bytes(png_bytes(encoded.stego), password)

    assert decoded.expertise == expertise and from_png.expertise == expertise
    assert decoded.dicom_identity == {}
    assert decoded.body_bytes == encoded.body_bytes == encoded.document_bytes + 16
    assert encoded.body_bytes <= encoded.body_capacity_bytes
    assert np.array_equal(decoded.mask.roni, encoded.mask.roni)


def test_roi_is_bit_identical_and_only_roni_lsbs_change(cover, encoded) -> None:
    difference = encoded.stego.pixels.astype(np.int16) - cover.pixels.astype(np.int16)
    changed = np.flatnonzero(difference.reshape(-1))

    assert np.array_equal(encoded.stego.pixels[encoded.mask.roi], cover.pixels[encoded.mask.roi])
    assert not difference[~encoded.mask.roni].any(), "no pixel outside the RONI may change"
    assert np.abs(difference).max() == 1
    assert np.array_equal(encoded.stego.pixels >> 1, cover.pixels >> 1)
    assert np.isin(changed, encoded.embedding_positions).all()
    assert encoded.embedding_positions.size == HEADER_BITS + encoded.body_bytes * 8
    assert np.unique(encoded.embedding_positions).size == encoded.embedding_positions.size


def test_header_is_readable_in_raster_order_without_a_key(encoded) -> None:
    positions = encoded.mask.positions()
    assert np.array_equal(encoded.embedding_positions[:HEADER_BITS], positions[:HEADER_BITS])
    bits = encoded.stego.pixels.reshape(-1)[positions[:32]] & 1
    assert np.packbits(bits).tobytes() == b"MDC2"


def test_every_encode_uses_a_fresh_salt_and_nonce(cover, config_d, password) -> None:
    first = embed_plaintext(cover, b"payload", password, mask_approved=True, config=config_d)
    second = embed_plaintext(cover, b"payload", password, mask_approved=True, config=config_d)

    assert first.header.salt != second.header.salt and first.header.nonce != second.header.nonce
    assert not np.array_equal(first.stego.pixels, second.stego.pixels)
    assert not np.array_equal(first.embedding_positions[HEADER_BITS:], second.embedding_positions[HEADER_BITS:])


def test_wrong_password_and_tampering_fail_with_one_identical_message(encoded, password) -> None:
    with pytest.raises(AuthenticationError) as wrong_password:
        decode_expertise(encoded.stego, "kata-sandi-yang-salah")
    body_position = int(encoded.embedding_positions[HEADER_BITS + 5])
    with pytest.raises(AuthenticationError) as tampered:
        decode_expertise(flip(encoded.stego, body_position), password)

    assert str(wrong_password.value) == str(tampered.value)
    assert "password salah, atau citra/payload telah berubah" in str(tampered.value)


def test_any_pixel_change_is_rejected(cover, encoded, password, rng) -> None:
    roi = np.flatnonzero(encoded.mask.roi.reshape(-1))
    unused = np.setdiff1d(encoded.mask.positions(), encoded.embedding_positions)
    marker = np.flatnonzero(encoded.mask.marker.reshape(-1))
    cases = {
        "roi lsb": flip(encoded.stego, int(rng.choice(roi))),
        "roi upper bit": flip(encoded.stego, int(rng.choice(roi)), 0x08),
        "unused roni lsb": flip(encoded.stego, int(rng.choice(unused))),
        "marker pixel": flip(encoded.stego, int(rng.choice(marker))),
        "body bit": flip(encoded.stego, int(encoded.embedding_positions[-1])),
        "salt bit": flip(encoded.stego, int(encoded.embedding_positions[60])),
        "nonce bit": flip(encoded.stego, int(encoded.embedding_positions[200])),
        "length bit": flip(encoded.stego, int(encoded.embedding_positions[HEADER_BITS - 1])),
        "magic bit": flip(encoded.stego, int(encoded.embedding_positions[0])),
        "flags bit": flip(encoded.stego, int(encoded.embedding_positions[46])),
    }
    for name, image in cases.items():
        with pytest.raises(MedCryptError):
            decode_expertise(image, password)
            pytest.fail(f"{name} was accepted")


def test_payload_transplanted_to_another_image_is_rejected(encoded, password) -> None:
    other = MedicalImage(encoded.stego.pixels[:, ::-1].copy())
    transplanted = other.with_pixels((other.pixels & 0xFE) | (encoded.stego.pixels & 1))
    with pytest.raises(MedCryptError):
        decode_expertise(transplanted, password)

    brighter = np.where(encoded.mask.roi, np.minimum(encoded.stego.pixels, 253) + 2, encoded.stego.pixels)
    with pytest.raises(MedCryptError):
        decode_expertise(encoded.stego.with_pixels(brighter.astype(np.uint8)), password)


def test_lossy_or_geometric_changes_never_return_data(encoded, password) -> None:
    buffer = io.BytesIO()
    Image.fromarray(encoded.stego.pixels).save(buffer, format="JPEG", quality=95)
    recompressed = np.asarray(Image.open(io.BytesIO(buffer.getvalue())), dtype=np.uint8)
    for pixels in (recompressed, encoded.stego.pixels[1:, 1:].copy(), np.rot90(encoded.stego.pixels).copy()):
        with pytest.raises(MedCryptError):
            decode_expertise(MedicalImage(pixels), password)


def test_image_without_payload_reports_unsupported(cover, password) -> None:
    with pytest.raises(UnsupportedPayloadError):
        decode_expertise(cover, password)
    with pytest.raises(UnsupportedPayloadError):
        decode_expertise(MedicalImage(np.zeros((64, 64), dtype=np.uint8)), password)


def test_encode_requires_mask_approval_and_a_twelve_character_password(cover, expertise, config_d) -> None:
    with pytest.raises(MaskApprovalRequiredError):
        encode_expertise(cover, expertise, "kata-sandi-uji-2026", mask_approved=False, config=config_d)
    with pytest.raises(ValueError, match="minimal 12"):
        encode_expertise(cover, expertise, "pendek", mask_approved=True, config=config_d)
    with pytest.raises(ValueError):
        encode_expertise(cover, dict(expertise, patient_name=""), "kata-sandi-uji-2026", mask_approved=True, config=config_d)


def test_capacity_boundaries_and_clear_error(cover, config_d, password) -> None:
    preview = inspect_capacity(cover)
    assert preview.body_capacity_bytes == (preview.roni_pixels - HEADER_BITS) // 8
    assert preview.max_plaintext_bytes == preview.body_capacity_bytes - 16

    largest = bytes(preview.max_plaintext_bytes)
    at_limit = embed_plaintext(cover, largest, password, mask_approved=True, config=config_d)
    assert at_limit.body_bytes == preview.body_capacity_bytes
    assert extract_plaintext(at_limit.stego, password).plaintext == largest

    with pytest.raises(InsufficientCapacityError, match="Kapasitas RONI tidak cukup"):
        embed_plaintext(cover, largest + b"x", password, mask_approved=True, config=config_d)
    no_body = MedicalImage(np.zeros((64, 64), dtype=np.uint8))
    with pytest.raises(InsufficientCapacityError):
        embed_plaintext(no_body, b"x", password, mask_approved=True, config=config_d)


def test_baseline_configurations_round_trip_and_touch_the_roi(cover, baseline_configs, config_d, password) -> None:
    anatomy_roi = inspect_capacity(cover).mask.roi
    payload = bytes(range(256)) * 4
    for config in (*baseline_configs, config_d):
        outcome = embed_plaintext(cover, payload, password, mask_approved=True, config=config)
        assert extract_plaintext(outcome.stego, password, mask_mode=config.mask_mode).plaintext == payload
        assert outcome.header.sequential == (config.code == "A")
        roi_changes = int((outcome.stego.pixels != cover.pixels)[anatomy_roi].sum())
        assert (roi_changes == 0) == (config.code == "D"), f"configuration {config.code}"

    sequential = embed_plaintext(cover, payload, password, mask_approved=True, config=baseline_configs[0])
    assert np.array_equal(sequential.embedding_positions, np.arange(sequential.embedding_positions.size))
    with pytest.raises(UnsupportedPayloadError):
        extract_plaintext(sequential.stego, password, mask_mode=MaskMode.ANATOMY)


def test_raw_payload_is_not_mistaken_for_an_expertise_document(cover, config_d, password) -> None:
    outcome = embed_plaintext(cover, b"bukan dokumen ekspertise", password, mask_approved=True, config=config_d)
    with pytest.raises(CorruptedPayloadError):
        decode_expertise(outcome.stego, password)


def test_sixteen_bit_png_round_trip(expertise, config_d, password) -> None:
    image = MedicalImage(synthetic_chest_phantom_16bit(256, seed=7, bits_stored=16), bits_stored=16)
    encoded = encode_expertise(image, expertise, password, mask_approved=True, config=config_d)
    stego_png = png_bytes(encoded.stego)

    assert load_image_bytes(stego_png).pixels.dtype == np.uint16
    assert decode_stego_bytes(stego_png, password).expertise == expertise
    assert np.array_equal(encoded.stego.pixels >> 1, image.pixels >> 1)
    with pytest.raises(MedCryptError):
        decode_expertise(MedicalImage((encoded.stego.pixels >> 8).astype(np.uint8)), password)


def test_standard_kdf_profile_round_trip(cover, expertise, password) -> None:
    encoded = encode_expertise(cover, expertise, password, mask_approved=True)
    assert encoded.kdf_seconds > 0
    assert decode_expertise(encoded.stego, password).expertise == expertise
