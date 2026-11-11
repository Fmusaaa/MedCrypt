"""In-memory DICOM read/write and header de-identification (PRD F7).

Only single-frame, unsigned, monochrome images are supported. Identity tags
are moved out of the header so they can travel inside the encrypted payload;
the output is written uncompressed (Explicit VR Little Endian).

This is a prototype de-identification of direct identifiers, not a complete
DICOM PS3.15 confidentiality profile: UIDs and study dates are not remapped
and burned-in pixel annotations are not removed.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
import io
from typing import Any

import numpy as np

from core.errors import DependencyUnavailableError, ImageValidationError
from services.image_service import MedicalImage, validate_medical_image

# Blanked (kept present, zero-length) because DICOM declares them type 2.
_BLANKED_KEYWORDS: tuple[str, ...] = (
    "PatientName",
    "PatientID",
    "PatientBirthDate",
    "PatientSex",
    "AccessionNumber",
    "ReferringPhysicianName",
    "StudyID",
)
# Removed outright because they are optional (type 3).
_REMOVED_KEYWORDS: tuple[str, ...] = (
    "PatientAge",
    "PatientBirthTime",
    "PatientAddress",
    "PatientTelephoneNumbers",
    "OtherPatientIDs",
    "OtherPatientNames",
    "PatientMotherBirthName",
    "InstitutionName",
    "InstitutionAddress",
    "PerformingPhysicianName",
    "OperatorsName",
)
IDENTITY_KEYWORDS: tuple[str, ...] = _BLANKED_KEYWORDS + _REMOVED_KEYWORDS
_DEIDENTIFICATION_METHOD = "MedCrypt v2: identity tags moved into AES-256-GCM payload"


@dataclass(frozen=True, slots=True)
class DicomImage:
    """A decoded DICOM object: pixels plus its parsed dataset, in memory only."""

    image: MedicalImage
    dataset: Any
    identity: dict[str, str]
    acquisition: dict[str, str]


def _pydicom():
    try:
        import pydicom
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise DependencyUnavailableError("pydicom dibutuhkan untuk membaca DICOM.") from exc
    return pydicom


def is_dicom(data: bytes) -> bool:
    """True when the bytes carry the DICOM Part 10 ``DICM`` preamble marker."""

    return len(data) > 132 and data[128:132] == b"DICM"


def _text(dataset: Any, keyword: str) -> str:
    value = dataset.get(keyword)
    if value is None:
        return ""
    if isinstance(value, (list, tuple)) or type(value).__name__ == "MultiValue":
        return "\\".join(str(item) for item in value)
    return str(value)


def read_dicom(data: bytes) -> DicomImage:
    """Parse a DICOM file and validate that MedCrypt can embed into it."""

    pydicom = _pydicom()
    if not is_dicom(data):
        raise ImageValidationError("Berkas bukan DICOM Part 10 yang valid.")
    try:
        dataset = pydicom.dcmread(io.BytesIO(data))
    except Exception as exc:
        raise ImageValidationError("Berkas DICOM tidak dapat dibaca.") from exc

    if int(dataset.get("SamplesPerPixel", 1)) != 1:
        raise ImageValidationError("Hanya DICOM grayscale satu kanal yang didukung.")
    photometric = str(dataset.get("PhotometricInterpretation", "")).strip()
    if photometric not in {"MONOCHROME1", "MONOCHROME2"}:
        raise ImageValidationError("Photometric Interpretation harus MONOCHROME1 atau MONOCHROME2.")
    if int(dataset.get("NumberOfFrames", 1)) != 1:
        raise ImageValidationError("DICOM multi-frame tidak didukung.")
    bits_allocated = int(dataset.get("BitsAllocated", 0))
    bits_stored = int(dataset.get("BitsStored", 0))
    if bits_allocated not in (8, 16) or not 8 <= bits_stored <= bits_allocated:
        raise ImageValidationError("Hanya Bits Allocated 8 atau 16 yang didukung.")
    if int(dataset.get("HighBit", bits_stored - 1)) != bits_stored - 1:
        raise ImageValidationError("High Bit harus sama dengan Bits Stored - 1.")
    if int(dataset.get("PixelRepresentation", 0)) != 0:
        raise ImageValidationError("Piksel bertanda (signed) tidak didukung.")
    try:
        raw = dataset.pixel_array
    except Exception as exc:
        raise ImageValidationError(
            "Data piksel DICOM tidak dapat didekode (transfer syntax terkompresi tidak didukung)."
        ) from exc
    pixels = np.ascontiguousarray(raw).astype(np.uint8 if bits_allocated == 8 else np.uint16)
    if not dataset.file_meta.TransferSyntaxUID.is_compressed and bits_stored < bits_allocated:
        # pydicom silently masks bits above Bits Stored; such data would be
        # lost on output, so it is rejected instead of being altered.
        stored = np.frombuffer(dataset.PixelData, dtype="<u2" if bits_allocated == 16 else np.uint8)
        if stored.size and int(stored[: pixels.size].max()) >= (1 << bits_stored):
            raise ImageValidationError("Nilai piksel DICOM melebihi rentang Bits Stored.")
    image = MedicalImage(
        pixels=pixels,
        bits_stored=bits_stored,
        inverted=photometric == "MONOCHROME1",
        source_format="DICOM",
        source_size_bytes=len(data),
    )
    validate_medical_image(image)
    identity = {
        keyword: _text(dataset, keyword) for keyword in IDENTITY_KEYWORDS if _text(dataset, keyword)
    }
    acquisition = {
        "modality": _text(dataset, "Modality"),
        "view_position": _text(dataset, "ViewPosition"),
        "patient_position": _text(dataset, "PatientPosition"),
        "kvp": _text(dataset, "KVP"),
        "exposure": _text(dataset, "Exposure"),
    }
    return DicomImage(image=image, dataset=dataset, identity=identity, acquisition=acquisition)


def write_stego_dicom(source: DicomImage, stego: MedicalImage, *, deidentify: bool = True) -> bytes:
    """Serialize stego pixels into a copy of the source dataset.

    The object gets a new SOP Instance UID because its pixel data differs from
    the source, and is written uncompressed so no bit of the payload is lost.
    """

    _pydicom()
    from pydicom.uid import ExplicitVRLittleEndian, generate_uid

    validate_medical_image(stego)
    if stego.pixels.shape != source.image.pixels.shape or stego.pixels.dtype != source.image.pixels.dtype:
        raise ImageValidationError("Piksel stego tidak cocok dengan DICOM sumber.")
    dataset = copy.deepcopy(source.dataset)
    if deidentify:
        for keyword in _BLANKED_KEYWORDS:
            if keyword in dataset:
                dataset.data_element(keyword).value = ""
        for keyword in _REMOVED_KEYWORDS:
            if keyword in dataset:
                delattr(dataset, keyword)
        dataset.remove_private_tags()
        dataset.PatientIdentityRemoved = "YES"
        dataset.DeidentificationMethod = _DEIDENTIFICATION_METHOD

    little_endian = stego.pixels.astype(stego.pixels.dtype.newbyteorder("<"), copy=False)
    payload = little_endian.tobytes(order="C")
    dataset.PixelData = payload + (b"\x00" if len(payload) % 2 else b"")
    dataset["PixelData"].VR = "OB" if stego.pixels.dtype == np.uint8 else "OW"
    dataset.file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
    new_uid = generate_uid()
    dataset.SOPInstanceUID = new_uid
    dataset.file_meta.MediaStorageSOPInstanceUID = new_uid
    buffer = io.BytesIO()
    dataset.save_as(buffer, enforce_file_format=True, implicit_vr=False, little_endian=True)
    return buffer.getvalue()
