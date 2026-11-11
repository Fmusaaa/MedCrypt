from __future__ import annotations

from dataclasses import replace
import json
import zlib

import pytest

from config import HEADER_BYTES, MAX_BODY_BYTES
from core.errors import CorruptedPayloadError, UnsupportedPayloadError
from core.payload import PublicHeader, parse_document, serialize_document, validate_expertise


def _header(**overrides) -> PublicHeader:
    values = dict(
        sixteen_bit=False,
        mask_mode=0,
        sequential=False,
        kdf_profile_id=1,
        inverted=False,
        salt=b"s" * 16,
        nonce=b"n" * 12,
        body_length=306,
    )
    values.update(overrides)
    return PublicHeader(**values)


def test_public_header_is_38_bytes_and_round_trips() -> None:
    header = _header()
    raw = header.to_bytes()

    assert HEADER_BYTES == 38 and len(raw) == 38
    assert raw[:4] == b"MDC2" and raw[4] == 2
    assert raw[6:22] == b"s" * 16 and raw[22:34] == b"n" * 12
    assert int.from_bytes(raw[34:], "big") == 306
    assert PublicHeader.parse(raw) == header


@pytest.mark.parametrize(
    "overrides",
    [
        {"sixteen_bit": True},
        {"mask_mode": 1},
        {"mask_mode": 2},
        {"sequential": True},
        {"kdf_profile_id": 0},
        {"kdf_profile_id": 2},
        {"inverted": True},
        {"sixteen_bit": True, "mask_mode": 2, "sequential": True, "kdf_profile_id": 2, "inverted": True},
    ],
)
def test_header_flags_round_trip(overrides) -> None:
    header = _header(**overrides)
    assert PublicHeader.parse(header.to_bytes()) == header


def test_header_rejects_bad_magic_version_flags_and_lengths() -> None:
    raw = bytearray(_header().to_bytes())
    for index, value in ((0, ord("X")), (4, 1), (5, 0x80), (5, 0x06), (5, 0x30)):
        corrupted = bytearray(raw)
        corrupted[index] = value
        with pytest.raises(UnsupportedPayloadError):
            PublicHeader.parse(bytes(corrupted))
    for length in (0, 15, MAX_BODY_BYTES + 1):
        corrupted = bytearray(raw)
        corrupted[34:] = length.to_bytes(4, "big")
        with pytest.raises(UnsupportedPayloadError):
            PublicHeader.parse(bytes(corrupted))
    with pytest.raises(UnsupportedPayloadError):
        PublicHeader.parse(bytes(raw[:-1]))


def test_expertise_validation_normalizes_fields(expertise) -> None:
    messy = dict(expertise, patient_name="  Pasien Sintetis 01 ", projection="pa", kv="120", mas="3.2", icd10="r91")
    assert validate_expertise(messy) == expertise

    minimal = validate_expertise({"patient_name": "A", "medical_record_number": "RM-1"})
    assert minimal["modality"] == "DX" and minimal["projection"] == "PA" and minimal["position"] == "ERECT"
    assert minimal["kv"] is None and minimal["mas"] is None and minimal["icd10"] == ""


@pytest.mark.parametrize(
    "change",
    [
        {"patient_name": ""},
        {"medical_record_number": "   "},
        {"projection": "OBLIQUE"},
        {"position": "PRONE"},
        {"modality": "MR"},
        {"sex": "X"},
        {"kv": "abc"},
        {"kv": 0},
        {"kv": 500},
        {"mas": -1},
        {"mas": True},
        {"icd10": "12345"},
        {"birth_date": "31-01-1980"},
        {"impression": 5},
        {"description": "x" * 5000},
        {"unknown_field": "x"},
    ],
)
def test_expertise_validation_rejects_bad_values(expertise, change) -> None:
    with pytest.raises(ValueError):
        validate_expertise(dict(expertise, **change))


def test_document_round_trip_is_compressed(expertise) -> None:
    long_text = dict(expertise, description=("Cor tidak membesar. Pulmo dalam batas normal. " * 40).strip())
    compressed = serialize_document(
        long_text, created_at="2026-11-11T00:00:00+00:00", dicom_identity={"PatientID": "RM-000123"}
    )
    parsed = parse_document(compressed)

    assert parsed["expertise"] == long_text
    assert parsed["dicom_identity"] == {"PatientID": "RM-000123"}
    assert parsed["created_at"] == "2026-11-11T00:00:00+00:00"
    assert len(compressed) < len(zlib.decompress(compressed)) / 3


def test_parse_document_rejects_malformed_authenticated_payloads(expertise) -> None:
    valid = json.loads(zlib.decompress(serialize_document(expertise, created_at="2026-11-11T00:00:00+00:00")))
    wrong_schema = dict(valid, schema="medcrypt.patient.v1")
    extra_key = dict(valid, extra=1)
    bad_expertise = dict(valid, expertise=dict(valid["expertise"], projection="OBLIQUE"))

    for document in (wrong_schema, extra_key, bad_expertise, [1, 2, 3]):
        with pytest.raises(CorruptedPayloadError):
            parse_document(zlib.compress(json.dumps(document).encode()))
    for garbage in (b"", b"bukan zlib", zlib.compress(b"bukan json"), zlib.compress(b"\xff\xfe")):
        with pytest.raises(CorruptedPayloadError):
            parse_document(garbage)
    with pytest.raises(CorruptedPayloadError):
        parse_document(zlib.compress(b"{}") + b"sisa")


def test_parse_document_bounds_decompression() -> None:
    bomb = zlib.compress(b" " * (8 * 1024 * 1024))
    assert len(bomb) < 16 * 1024
    with pytest.raises(CorruptedPayloadError):
        parse_document(bomb)


def test_header_dataclass_rejects_invalid_construction() -> None:
    with pytest.raises(ValueError):
        _header(salt=b"pendek")
    with pytest.raises(ValueError):
        _header(mask_mode=3)
    with pytest.raises(ValueError):
        replace(_header(), body_length=1)
