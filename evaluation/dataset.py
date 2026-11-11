"""Dataset access for the evaluation protocol.

Only public, de-identified datasets (for example NIH ChestX-ray14) and the
built-in synthetic phantoms may be used. Images are read into memory and are
never copied or re-saved by this module.
"""

from __future__ import annotations

import csv
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from core.errors import ImageValidationError
from services.demo_service import synthetic_chest_phantom
from services.dicom_io import is_dicom, read_dicom
from services.image_service import MedicalImage, load_image_bytes

BoundingBox = tuple[int, int, int, int]
_IMAGE_SUFFIXES = frozenset({".png", ".bmp", ".tif", ".tiff", ".dcm"})
GROUP_LESION = "nodule_mass"
GROUP_NORMAL = "no_finding"


@dataclass(frozen=True, slots=True)
class DatasetItem:
    """One cover image with its label group and optional lesion boxes."""

    image_id: str
    image: MedicalImage
    group: str = "unlabelled"
    lesion_boxes: tuple[BoundingBox, ...] = ()


def load_image_file(path: Path) -> MedicalImage:
    data = path.read_bytes()
    if is_dicom(data):
        return read_dicom(data).image
    return load_image_bytes(data)


def synthetic_dataset(count: int, *, size: int = 512, seed: int = 2026) -> Iterator[DatasetItem]:
    """Yield seeded phantoms; even indices carry a nodule, odd ones do not."""

    if count < 1:
        raise ValueError("Jumlah fantom harus positif.")
    for index in range(count):
        has_nodule = index % 2 == 0
        phantom = synthetic_chest_phantom(size, seed=seed + index, nodule=has_nodule)
        yield DatasetItem(
            image_id=f"phantom_{seed + index:06d}",
            image=MedicalImage(phantom.pixels, source_format="SYNTHETIC"),
            group=GROUP_LESION if has_nodule else GROUP_NORMAL,
            lesion_boxes=(phantom.nodule_bbox,) if phantom.nodule_bbox else (),
        )


def folder_dataset(
    folder: Path,
    *,
    selection: Sequence[tuple[str, str]] | None = None,
    lesion_boxes: Mapping[str, Sequence[BoundingBox]] | None = None,
    limit: int | None = None,
) -> Iterator[DatasetItem]:
    """Yield images from ``folder`` in a stable order.

    ``selection`` is an ordered list of ``(file name, group)`` pairs, usually
    from :func:`sample_nih_chestxray14`. Without it every supported image in
    the folder is used, sorted by name. Unreadable files raise an error
    rather than being skipped silently.
    """

    if not folder.is_dir():
        raise ImageValidationError(f"Folder dataset tidak ditemukan: {folder}")
    if selection is None:
        names = sorted(p.name for p in folder.iterdir() if p.suffix.lower() in _IMAGE_SUFFIXES)
        selection = [(name, "unlabelled") for name in names]
    if not selection:
        raise ImageValidationError("Folder dataset tidak berisi citra yang didukung.")
    for index, (name, group) in enumerate(selection):
        if limit is not None and index >= limit:
            return
        path = folder / name
        if not path.is_file():
            raise ImageValidationError(f"Citra dataset tidak ditemukan: {name}")
        boxes = tuple(lesion_boxes.get(name, ())) if lesion_boxes else ()
        yield DatasetItem(image_id=name, image=load_image_file(path), group=group, lesion_boxes=boxes)


def sample_nih_chestxray14(
    data_entry_csv: Path, *, per_group: int = 100, seed: int = 2026
) -> list[tuple[str, str]]:
    """Reproducibly sample PA images from NIH ChestX-ray14's ``Data_Entry_2017.csv``.

    Returns ``per_group`` images labelled Nodule or Mass followed by
    ``per_group`` images labelled No Finding, all with View Position PA and at
    most one image per patient. The same CSV and seed always give the same
    list.
    """

    lesion: list[tuple[str, str]] = []
    normal: list[tuple[str, str]] = []
    with data_entry_csv.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row.get("View Position", "").strip().upper() != "PA":
                continue
            findings = {label.strip() for label in row.get("Finding Labels", "").split("|")}
            entry = (row["Image Index"].strip(), row.get("Patient ID", "").strip())
            if findings & {"Nodule", "Mass"}:
                lesion.append(entry)
            elif findings == {"No Finding"}:
                normal.append(entry)

    rng = np.random.default_rng(seed)
    used_patients: set[str] = set()
    selection: list[tuple[str, str]] = []
    for group, entries in ((GROUP_LESION, lesion), (GROUP_NORMAL, normal)):
        entries = sorted(entries)
        chosen = 0
        for position in rng.permutation(len(entries)):
            name, patient = entries[int(position)]
            if patient and patient in used_patients:
                continue
            used_patients.add(patient)
            selection.append((name, group))
            chosen += 1
            if chosen == per_group:
                break
        if chosen < per_group:
            raise ValueError(f"Hanya tersedia {chosen} citra PA untuk kelompok {group}.")
    return selection


def load_nih_bounding_boxes(bbox_csv: Path) -> dict[str, list[BoundingBox]]:
    """Read Nodule/Mass boxes from NIH ``BBox_List_2017.csv`` as ``(x, y, w, h)``."""

    boxes: dict[str, list[BoundingBox]] = {}
    with bbox_csv.open(newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        next(reader, None)
        for row in reader:
            if len(row) < 6 or row[1].strip() not in {"Nodule", "Mass"}:
                continue
            x, y, width, height = (float(value) for value in row[2:6])
            boxes.setdefault(row[0].strip(), []).append(
                (int(x), int(y), max(1, int(round(width))), max(1, int(round(height))))
            )
    return boxes
