"""MedCrypt v2 public header and the encrypted radiology-expertise document."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
import json
import re
import struct
import zlib
from collections.abc import Mapping
from typing import Any

from config import (
    GCM_NONCE_BYTES,
    GCM_TAG_BYTES,
    HEADER_BYTES,
    MAX_BODY_BYTES,
    MAX_DOCUMENT_BYTES,
    MAX_SHORT_FIELD_LENGTH,
    MAX_TEXT_FIELD_LENGTH,
    PROTOCOL_MAGIC,
    PROTOCOL_VERSION,
    SALT_BYTES,
)
from core.errors import CorruptedPayloadError, UnsupportedPayloadError

_HEADER = struct.Struct(">4sBB16s12sI")
assert _HEADER.size == HEADER_BYTES

# Flags byte layout (bit 0 is least significant).
_FLAG_SIXTEEN_BIT = 0x01
_FLAG_MASK_MODE_SHIFT = 1
_FLAG_MASK_MODE_BITS = 0x03
_FLAG_SEQUENTIAL = 0x08
_FLAG_KDF_SHIFT = 4
_FLAG_KDF_BITS = 0x03
_FLAG_INVERTED = 0x40
_FLAG_RESERVED = 0x80

_NOT_MEDCRYPT = "Tidak ditemukan payload MedCrypt v2 yang valid pada citra ini."


@dataclass(frozen=True, slots=True)
class PublicHeader:
    """The fixed 38-byte header stored in raster order at the start of the RONI.

    It is public: a decoder needs the salt before it can derive any key. It
    holds no patient data and is authenticated through the image fingerprint.
    """

    sixteen_bit: bool
    mask_mode: int
    sequential: bool
    kdf_profile_id: int
    inverted: bool
    salt: bytes
    nonce: bytes
    body_length: int

    def __post_init__(self) -> None:
        if not 0 <= self.mask_mode <= 2:
            raise ValueError("Mode mask pada header tidak dikenal.")
        if not 0 <= self.kdf_profile_id <= 2:
            raise ValueError("Profil KDF pada header tidak dikenal.")
        if len(self.salt) != SALT_BYTES:
            raise ValueError("Salt header harus 16 byte.")
        if len(self.nonce) != GCM_NONCE_BYTES:
            raise ValueError("Nonce header harus 12 byte.")
        if not GCM_TAG_BYTES <= self.body_length <= MAX_BODY_BYTES:
            raise ValueError("Panjang body berada di luar batas protokol.")

    @property
    def flags(self) -> int:
        return (
            (_FLAG_SIXTEEN_BIT if self.sixteen_bit else 0)
            | (self.mask_mode << _FLAG_MASK_MODE_SHIFT)
            | (_FLAG_SEQUENTIAL if self.sequential else 0)
            | (self.kdf_profile_id << _FLAG_KDF_SHIFT)
            | (_FLAG_INVERTED if self.inverted else 0)
        )

    def to_bytes(self) -> bytes:
        return _HEADER.pack(
            PROTOCOL_MAGIC, PROTOCOL_VERSION, self.flags, self.salt, self.nonce, self.body_length
        )

    @classmethod
    def parse(cls, raw: bytes) -> "PublicHeader":
        """Parse untrusted header bytes, bounding every field before use."""

        if len(raw) != HEADER_BYTES:
            raise UnsupportedPayloadError(_NOT_MEDCRYPT)
        magic, version, flags, salt, nonce, body_length = _HEADER.unpack(raw)
        if magic != PROTOCOL_MAGIC or version != PROTOCOL_VERSION or flags & _FLAG_RESERVED:
            raise UnsupportedPayloadError(_NOT_MEDCRYPT)
        try:
            return cls(
                sixteen_bit=bool(flags & _FLAG_SIXTEEN_BIT),
                mask_mode=(flags >> _FLAG_MASK_MODE_SHIFT) & _FLAG_MASK_MODE_BITS,
                sequential=bool(flags & _FLAG_SEQUENTIAL),
                kdf_profile_id=(flags >> _FLAG_KDF_SHIFT) & _FLAG_KDF_BITS,
                inverted=bool(flags & _FLAG_INVERTED),
                salt=salt,
                nonce=nonce,
                body_length=body_length,
            )
        except ValueError as exc:
            raise UnsupportedPayloadError(_NOT_MEDCRYPT) from exc


# --- Radiology expertise document -------------------------------------------

EXPERTISE_SCHEMA = "medcrypt.expertise.v2"

MODALITIES = ("DX", "CR", "CT")
PROJECTIONS = ("PA", "AP", "LATERAL", "RLD")
POSITIONS = ("ERECT", "SUPINE", "DECUBITUS")
SEXES = ("", "L", "P")

# (field, required, maximum UTF-8 length)
_TEXT_FIELDS: tuple[tuple[str, bool, int], ...] = (
    ("patient_name", True, MAX_SHORT_FIELD_LENGTH),
    ("medical_record_number", True, MAX_SHORT_FIELD_LENGTH),
    ("accession_number", False, MAX_SHORT_FIELD_LENGTH),
    ("clinical_info", False, MAX_TEXT_FIELD_LENGTH),
    ("description", False, MAX_TEXT_FIELD_LENGTH),
    ("impression", False, MAX_TEXT_FIELD_LENGTH),
)
EXPERTISE_FIELDS: tuple[str, ...] = (
    "patient_name",
    "birth_date",
    "sex",
    "medical_record_number",
    "accession_number",
    "modality",
    "projection",
    "position",
    "kv",
    "mas",
    "clinical_info",
    "description",
    "impression",
    "icd10",
)
_ICD10 = re.compile(r"^[A-Z][0-9]{2}(\.[0-9A-Z]{1,4})?$")
_MAX_KV = 200.0
_MAX_MAS = 2_000.0
_MAX_IDENTITY_TAGS = 64


def _clean_text(record: Mapping[str, Any], field: str, required: bool, limit: int) -> str:
    value = record.get(field, "")
    if not isinstance(value, str):
        raise ValueError(f"Field '{field}' harus berupa teks.")
    cleaned = value.strip()
    if required and not cleaned:
        raise ValueError(f"Field '{field}' wajib diisi.")
    if len(cleaned.encode("utf-8")) > limit:
        raise ValueError(f"Field '{field}' melebihi batas panjang.")
    return cleaned


def _choice(record: Mapping[str, Any], field: str, choices: tuple[str, ...]) -> str:
    value = record.get(field, choices[0])
    if not isinstance(value, str) or value.strip().upper() not in choices:
        raise ValueError(f"Field '{field}' harus salah satu dari: {', '.join(c or '-' for c in choices)}.")
    return value.strip().upper()


def _exposure(record: Mapping[str, Any], field: str, maximum: float) -> float | None:
    value = record.get(field)
    if value is None or value == "":
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError(f"Field '{field}' harus berupa angka.")
    try:
        number = float(value)
    except ValueError as exc:
        raise ValueError(f"Field '{field}' harus berupa angka.") from exc
    if not 0.0 < number <= maximum:
        raise ValueError(f"Field '{field}' berada di luar rentang yang wajar.")
    return round(number, 3)


def validate_expertise(record: Mapping[str, Any]) -> dict[str, Any]:
    """Validate and normalize a radiology expertise record (PRD F2)."""

    if not isinstance(record, Mapping):
        raise ValueError("Ekspertise harus berupa pemetaan field.")
    if set(record).difference(EXPERTISE_FIELDS):
        raise ValueError("Ekspertise memuat field yang tidak didukung.")
    normalized: dict[str, Any] = {}
    for field, required, limit in _TEXT_FIELDS:
        normalized[field] = _clean_text(record, field, required, limit)

    birth_date = _clean_text(record, "birth_date", False, 10)
    if birth_date:
        try:
            date.fromisoformat(birth_date)
        except ValueError as exc:
            raise ValueError("Tanggal lahir harus berformat YYYY-MM-DD.") from exc
    normalized["birth_date"] = birth_date
    normalized["sex"] = _choice(record, "sex", SEXES)
    normalized["modality"] = _choice(record, "modality", MODALITIES)
    normalized["projection"] = _choice(record, "projection", PROJECTIONS)
    normalized["position"] = _choice(record, "position", POSITIONS)
    normalized["kv"] = _exposure(record, "kv", _MAX_KV)
    normalized["mas"] = _exposure(record, "mas", _MAX_MAS)
    icd10 = _clean_text(record, "icd10", False, 8).upper()
    if icd10 and not _ICD10.fullmatch(icd10):
        raise ValueError("Kode ICD-10 tidak valid (contoh: R91 atau C34.1).")
    normalized["icd10"] = icd10
    return {field: normalized[field] for field in EXPERTISE_FIELDS}


def validate_dicom_identity(identity: Mapping[str, Any] | None) -> dict[str, str]:
    """Validate the DICOM identity tags moved out of a de-identified header."""

    if identity is None:
        return {}
    if not isinstance(identity, Mapping) or len(identity) > _MAX_IDENTITY_TAGS:
        raise ValueError("Identitas DICOM tidak valid.")
    cleaned: dict[str, str] = {}
    for keyword, value in identity.items():
        if not isinstance(keyword, str) or not keyword.isalnum() or len(keyword) > 64:
            raise ValueError("Kata kunci tag DICOM tidak valid.")
        if not isinstance(value, str) or len(value.encode("utf-8")) > MAX_TEXT_FIELD_LENGTH:
            raise ValueError("Nilai tag DICOM tidak valid.")
        cleaned[keyword] = value
    return dict(sorted(cleaned.items()))


def utc_timestamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def serialize_document(
    expertise: Mapping[str, Any],
    *,
    created_at: str,
    dicom_identity: Mapping[str, Any] | None = None,
) -> bytes:
    """Return the zlib-compressed canonical JSON that AES-GCM will encrypt."""

    if not isinstance(created_at, str) or not 0 < len(created_at) <= 40:
        raise ValueError("Cap waktu payload tidak valid.")
    document = {
        "schema": EXPERTISE_SCHEMA,
        "created_at": created_at,
        "expertise": validate_expertise(expertise),
        "dicom_identity": validate_dicom_identity(dicom_identity),
    }
    encoded = json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(
        "utf-8"
    )
    if len(encoded) > MAX_DOCUMENT_BYTES:
        raise ValueError("Dokumen ekspertise melebihi batas ukuran.")
    return zlib.compress(encoded, level=9)


def parse_document(compressed: bytes) -> dict[str, Any]:
    """Decompress and strictly validate an *authenticated* expertise document."""

    malformed = "Payload terautentikasi, tetapi bukan dokumen ekspertise MedCrypt yang valid."
    try:
        decompressor = zlib.decompressobj()
        encoded = decompressor.decompress(compressed, MAX_DOCUMENT_BYTES)
        if decompressor.unconsumed_tail or not decompressor.eof or decompressor.unused_data:
            raise CorruptedPayloadError(malformed)
        parsed = json.loads(encoded.decode("utf-8"))
    except (zlib.error, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CorruptedPayloadError(malformed) from exc
    if (
        not isinstance(parsed, dict)
        or parsed.get("schema") != EXPERTISE_SCHEMA
        or set(parsed) != {"schema", "created_at", "expertise", "dicom_identity"}
        or not isinstance(parsed["created_at"], str)
        or not isinstance(parsed["expertise"], dict)
    ):
        raise CorruptedPayloadError(malformed)
    try:
        parsed["expertise"] = validate_expertise(parsed["expertise"])
        parsed["dicom_identity"] = validate_dicom_identity(parsed["dicom_identity"])
    except ValueError as exc:
        raise CorruptedPayloadError(malformed) from exc
    return parsed
