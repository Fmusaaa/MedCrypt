"""Deterministic synthetic chest phantoms for demonstrations and tests.

A phantom is a geometric drawing with the gross intensity layout of a PA
chest radiograph: black direct-exposure air, a bright body silhouette,
radiolucent lung fields, a radiopaque mediastinum, ribs, an R marker and an
optional nodule. It contains no patient data and no real anatomy, and results
measured on it say nothing about real radiographs.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import ndimage


@dataclass(frozen=True, slots=True)
class ChestPhantom:
    """8-bit phantom pixels plus the lesion bounding box ``(x, y, w, h)``."""

    pixels: np.ndarray
    nodule_bbox: tuple[int, int, int, int] | None
    lung_mask: np.ndarray


def _ellipse(yy: np.ndarray, xx: np.ndarray, cy: float, cx: float, ry: float, rx: float) -> np.ndarray:
    return ((yy - cy) / ry) ** 2 + ((xx - cx) / rx) ** 2 <= 1.0


def synthetic_chest_phantom(
    size: int = 512, *, seed: int = 0, nodule: bool = True, lateral_leak: bool = False
) -> ChestPhantom:
    """Draw a seeded phantom; ``seed`` jitters body habitus and positioning.

    ``lateral_leak`` opens a lung-density channel from one lung to the outside
    air, reproducing the over-penetrated chest wall that defeats hole filling.
    """

    if size < 128:
        raise ValueError("Ukuran fantom minimal 128 piksel.")
    # Phantom drawing only: this generator is never used for security work.
    rng = np.random.default_rng(seed)
    scale = size / 512.0
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float64)
    centre = size / 2.0 + rng.uniform(-10, 10) * scale
    half_width = rng.uniform(0.30, 0.36) * size
    shoulder_y = rng.uniform(0.20, 0.25) * size

    image = np.full((size, size), 4.0)
    trunk = (np.abs(xx - centre) <= half_width) & (yy >= shoulder_y)
    shoulders = _ellipse(yy, xx, shoulder_y + 0.03 * size, centre, 0.09 * size, half_width + 0.07 * size)
    neck = (np.abs(xx - centre) <= 0.085 * size) & (yy <= shoulder_y + 0.02 * size)
    body = trunk | shoulders | neck
    image[body] = 150.0 + 14.0 * np.cos((xx[body] - centre) / half_width * 1.2)

    lung_ry, lung_rx = 0.26 * size, 0.125 * size
    lung_cy = shoulder_y + 0.31 * size
    offset = 0.17 * size
    right_lung = _ellipse(yy, xx, lung_cy, centre - offset, lung_ry, lung_rx)
    left_lung = _ellipse(yy, xx, lung_cy, centre + offset, lung_ry, lung_rx)
    heart = _ellipse(yy, xx, lung_cy + 0.14 * size, centre + 0.07 * size, 0.11 * size, 0.12 * size)
    lungs = (right_lung | left_lung) & ~heart
    image[lungs] = 58.0

    ribs = lungs & (np.sin((yy + 0.35 * np.abs(xx - centre)) / (11.0 * scale)) > 0.72)
    image[ribs] += 26.0
    mediastinum = (np.abs(xx - centre) <= 0.045 * size) & (yy >= shoulder_y) | heart
    image[mediastinum & body] = 196.0
    clavicles = body & (np.abs(yy - (shoulder_y + 0.05 * size) - 0.12 * np.abs(xx - centre)) <= 3.5 * scale)
    image[clavicles & (np.abs(xx - centre) > 0.05 * size)] = 214.0

    if lateral_leak:
        leak = (np.abs(yy - lung_cy) <= 9 * scale) & (xx <= centre - offset)
        image[leak] = 58.0
        lungs = lungs | (leak & body)

    nodule_bbox: tuple[int, int, int, int] | None = None
    if nodule:
        radius = max(4.0, rng.uniform(6.0, 11.0) * scale)
        cy = lung_cy + rng.uniform(-0.10, 0.06) * size
        cx = centre - offset + rng.uniform(-0.04, 0.03) * size
        distance = np.hypot(yy - cy, xx - cx)
        image += 62.0 * np.clip(1.0 - distance / radius, 0.0, 1.0) ** 0.6
        nodule_bbox = (
            int(cx - radius),
            int(cy - radius),
            int(2 * radius) + 1,
            int(2 * radius) + 1,
        )

    image = ndimage.gaussian_filter(image, sigma=1.2 * scale)
    # Quantum-noise stand-in: tissue is noisier than direct-exposure air.
    image += rng.normal(0.0, 1.0, image.shape) * np.where(body, 3.0, 1.2)

    marker = max(10, int(26 * scale))
    top, left = int(0.05 * size), int(0.06 * size)
    image[top : top + marker, left : left + marker // 4] = 250.0
    image[top : top + marker // 4, left : left + marker * 2 // 3] = 250.0
    image[top + marker // 2 - marker // 8 : top + marker // 2 + marker // 8, left : left + marker * 2 // 3] = 250.0
    image[top : top + marker // 2, left + marker * 2 // 3 - marker // 4 : left + marker * 2 // 3] = 250.0

    return ChestPhantom(
        pixels=np.clip(np.rint(image), 0, 255).astype(np.uint8),
        nodule_bbox=nodule_bbox,
        lung_mask=lungs,
    )


def synthetic_chest_phantom_16bit(size: int = 512, *, seed: int = 0, bits_stored: int = 12) -> np.ndarray:
    """Return the phantom rescaled to an unsigned ``bits_stored``-bit range."""

    if not 9 <= bits_stored <= 16:
        raise ValueError("Bits Stored fantom 16-bit harus 9–16.")
    phantom = synthetic_chest_phantom(size, seed=seed)
    rng = np.random.default_rng(seed + 1)
    shift = bits_stored - 8
    fine = rng.integers(0, 1 << shift, phantom.pixels.shape, dtype=np.uint16)
    return (phantom.pixels.astype(np.uint16) << shift) | fine


def synthetic_dicom_bytes(size: int = 512, *, seed: int = 0, bits_stored: int = 12) -> bytes:
    """Build an in-memory DX DICOM file around the 16-bit phantom.

    Every identity value is an obvious placeholder, so the de-identification
    workflow can be demonstrated without any real DICOM object.
    """

    try:
        from pydicom.dataset import Dataset, FileMetaDataset
        from pydicom.uid import ExplicitVRLittleEndian, generate_uid
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise RuntimeError("pydicom dibutuhkan untuk membuat fantom DICOM.") from exc
    import io

    pixels = synthetic_chest_phantom_16bit(size, seed=seed, bits_stored=bits_stored)
    sop_class = "1.2.840.10008.5.1.4.1.1.1.1"  # Digital X-Ray Image Storage - For Presentation
    meta = FileMetaDataset()
    meta.MediaStorageSOPClassUID = sop_class
    meta.MediaStorageSOPInstanceUID = generate_uid()
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    dataset = Dataset()
    dataset.file_meta = meta
    dataset.SOPClassUID = sop_class
    dataset.SOPInstanceUID = meta.MediaStorageSOPInstanceUID
    dataset.StudyInstanceUID = generate_uid()
    dataset.SeriesInstanceUID = generate_uid()
    dataset.PatientName = "SINTETIS^PASIEN"
    dataset.PatientID = f"RM-SIM-{seed:04d}"
    dataset.PatientBirthDate = "19800131"
    dataset.PatientSex = "M"
    dataset.AccessionNumber = f"ACC-SIM-{seed:04d}"
    dataset.ReferringPhysicianName = "SINTETIS^DOKTER"
    dataset.InstitutionName = "RS Sintetis MedCrypt"
    dataset.StudyDate = "20261111"
    dataset.Modality = "DX"
    dataset.ViewPosition = "PA"
    dataset.KVP = "120"
    dataset.Exposure = 3
    dataset.Rows, dataset.Columns = pixels.shape
    dataset.SamplesPerPixel = 1
    dataset.PhotometricInterpretation = "MONOCHROME2"
    dataset.BitsAllocated = 16
    dataset.BitsStored = bits_stored
    dataset.HighBit = bits_stored - 1
    dataset.PixelRepresentation = 0
    dataset.PixelData = pixels.astype("<u2").tobytes()
    buffer = io.BytesIO()
    dataset.save_as(buffer, enforce_file_format=True, implicit_vr=False, little_endian=True)
    return buffer.getvalue()
