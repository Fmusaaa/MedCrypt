from __future__ import annotations

import io

import numpy as np
import pydicom
import pytest
from pydicom.uid import ImplicitVRLittleEndian

from core.errors import AuthenticationError, ImageValidationError
from services.decode_service import decode_stego_bytes
from services.demo_service import synthetic_dicom_bytes
from services.dicom_io import IDENTITY_KEYWORDS, is_dicom, read_dicom, write_stego_dicom
from services.encode_service import encode_expertise


def _rewrite(data: bytes, *, implicit_vr: bool = False, **attributes) -> bytes:
    dataset = pydicom.dcmread(io.BytesIO(data))
    for keyword, value in attributes.items():
        setattr(dataset, keyword, value)
    if implicit_vr:
        dataset.file_meta.TransferSyntaxUID = ImplicitVRLittleEndian
    buffer = io.BytesIO()
    dataset.save_as(buffer, enforce_file_format=True, implicit_vr=implicit_vr, little_endian=True)
    return buffer.getvalue()


@pytest.fixture(scope="module")
def dicom_bytes() -> bytes:
    return synthetic_dicom_bytes(256, seed=5)


def test_read_dicom_follows_bits_stored_and_extracts_identity(dicom_bytes) -> None:
    dicom = read_dicom(dicom_bytes)

    assert is_dicom(dicom_bytes) and not is_dicom(b"\x89PNG" + b"\x00" * 200)
    assert dicom.image.pixels.dtype == np.uint16 and dicom.image.bits_stored == 12
    assert dicom.image.pixels.max() < 4096 and not dicom.image.inverted
    assert dicom.identity["PatientName"] == "SINTETIS^PASIEN"
    assert dicom.identity["PatientID"] == "RM-SIM-0005"
    assert dicom.acquisition == {
        "modality": "DX", "view_position": "PA", "patient_position": "", "kvp": "120", "exposure": "3",
    }


def test_dicom_round_trip_deidentifies_header_and_recovers_identity(dicom_bytes, expertise, config_d, password) -> None:
    source = read_dicom(dicom_bytes)
    encoded = encode_expertise(
        source.image, expertise, password, mask_approved=True, dicom_identity=source.identity, config=config_d
    )
    stego_bytes = write_stego_dicom(source, encoded.stego, deidentify=True)
    reread = pydicom.dcmread(io.BytesIO(stego_bytes))

    for keyword in IDENTITY_KEYWORDS:
        assert not str(reread.get(keyword, "")), f"{keyword} must be blank or absent"
    assert reread.PatientIdentityRemoved == "YES" and "MedCrypt" in reread.DeidentificationMethod
    assert reread.file_meta.TransferSyntaxUID == pydicom.uid.ExplicitVRLittleEndian
    assert reread.SOPInstanceUID != source.dataset.SOPInstanceUID
    assert reread.BitsStored == 12 and reread.Modality == "DX"
    assert np.array_equal(reread.pixel_array, encoded.stego.pixels)
    assert b"SINTETIS" not in stego_bytes and b"RM-SIM-0005" not in stego_bytes

    decoded = decode_stego_bytes(stego_bytes, password)
    assert decoded.expertise == expertise
    assert decoded.dicom_identity == dict(sorted(source.identity.items()))
    assert source.dataset.PatientName == "SINTETIS^PASIEN", "the caller's dataset is never mutated"

    with pytest.raises(AuthenticationError):
        decode_stego_bytes(stego_bytes, "kata-sandi-yang-salah")


def test_roi_is_bit_identical_in_sixteen_bit_dicom(dicom_bytes, expertise, config_d, password) -> None:
    source = read_dicom(dicom_bytes)
    encoded = encode_expertise(source.image, expertise, password, mask_approved=True, config=config_d)
    difference = encoded.stego.pixels.astype(np.int32) - source.image.pixels.astype(np.int32)

    assert np.abs(difference).max() == 1
    assert not difference[~encoded.mask.roni].any()
    assert np.array_equal(encoded.stego.pixels >> 1, source.image.pixels >> 1)


def test_implicit_vr_and_monochrome1_sources_are_supported(dicom_bytes, expertise, config_d, password) -> None:
    implicit = read_dicom(_rewrite(dicom_bytes, implicit_vr=True))
    assert np.array_equal(implicit.image.pixels, read_dicom(dicom_bytes).image.pixels)

    original = read_dicom(dicom_bytes).image.pixels
    inverted_bytes = _rewrite(
        dicom_bytes, PhotometricInterpretation="MONOCHROME1", PixelData=(4095 - original).astype("<u2").tobytes()
    )
    inverted = read_dicom(inverted_bytes)
    assert inverted.image.inverted
    encoded = encode_expertise(inverted.image, expertise, password, mask_approved=True, config=config_d)
    assert decode_stego_bytes(write_stego_dicom(inverted, encoded.stego), password).expertise == expertise
    # Air is stored bright in MONOCHROME1, so embedding must land on high values.
    assert inverted.image.pixels[encoded.mask.roni].mean() > 3500


@pytest.mark.parametrize(
    "attributes",
    [
        {"PhotometricInterpretation": "RGB"},
        {"SamplesPerPixel": 3},
        {"NumberOfFrames": 2},
        {"PixelRepresentation": 1},
        {"BitsAllocated": 32},
        {"HighBit": 15},
    ],
)
def test_unsupported_dicom_layouts_are_rejected(dicom_bytes, attributes) -> None:
    with pytest.raises(ImageValidationError):
        read_dicom(_rewrite(dicom_bytes, **attributes))


def test_non_dicom_and_out_of_range_pixels_are_rejected(dicom_bytes) -> None:
    with pytest.raises(ImageValidationError):
        read_dicom(b"bukan dicom")
    shape = read_dicom(dicom_bytes).image.pixels.shape
    overflow = np.full(shape, 60000, dtype="<u2").tobytes()
    with pytest.raises(ImageValidationError):
        read_dicom(_rewrite(dicom_bytes, PixelData=overflow))
