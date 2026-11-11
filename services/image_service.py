"""In-memory loading, validation and lossless serialization of grayscale images."""

from __future__ import annotations

from dataclasses import dataclass
import io

import numpy as np
from PIL import Image, UnidentifiedImageError

from config import MAX_IMAGE_PIXELS, MIN_IMAGE_SIDE, STEGO_OUTPUT_FORMAT, SUPPORTED_INPUT_FORMATS
from core.errors import ImageValidationError

_SIXTEEN_BIT_MODES = frozenset({"I;16", "I;16L", "I;16B", "I;16N", "I"})
_COLOUR_MODES = frozenset({"RGB", "RGBA", "P", "LA", "1"})


@dataclass(frozen=True, slots=True)
class MedicalImage:
    """A single-frame, single-channel radiograph held only in memory.

    ``inverted`` is true for MONOCHROME1 data, where air is stored bright.
    """

    pixels: np.ndarray
    bits_stored: int = 8
    inverted: bool = False
    source_format: str = "ARRAY"
    source_size_bytes: int = 0
    converted_to_grayscale: bool = False

    @property
    def height(self) -> int:
        return int(self.pixels.shape[0])

    @property
    def width(self) -> int:
        return int(self.pixels.shape[1])

    @property
    def max_value(self) -> int:
        return (1 << self.bits_stored) - 1

    def with_pixels(self, pixels: np.ndarray) -> "MedicalImage":
        """Return the same image description around new pixel data."""

        return MedicalImage(
            pixels, self.bits_stored, self.inverted, self.source_format, self.source_size_bytes,
            self.converted_to_grayscale,
        )


def validate_medical_image(image: MedicalImage) -> None:
    """Check layout, depth and size before any processing or allocation."""

    pixels = image.pixels
    if not isinstance(pixels, np.ndarray) or pixels.ndim != 2:
        raise ImageValidationError("Citra harus grayscale satu kanal (larik 2-D).")
    if pixels.dtype not in (np.uint8, np.uint16):
        raise ImageValidationError("Hanya citra 8-bit atau 16-bit tak bertanda yang didukung.")
    if not 8 <= image.bits_stored <= pixels.dtype.itemsize * 8:
        raise ImageValidationError("Bits Stored tidak sesuai dengan kedalaman piksel.")
    if pixels.dtype == np.uint8 and image.bits_stored != 8:
        raise ImageValidationError("Citra 8-bit harus memiliki Bits Stored = 8.")
    height, width = pixels.shape
    if min(height, width) < MIN_IMAGE_SIDE:
        raise ImageValidationError(f"Citra terlalu kecil (minimal {MIN_IMAGE_SIDE} piksel per sisi).")
    if height * width > MAX_IMAGE_PIXELS:
        raise ImageValidationError("Ukuran citra melebihi batas aman prototipe.")
    if image.bits_stored < 16 and int(pixels.max()) > image.max_value:
        raise ImageValidationError("Nilai piksel melebihi rentang Bits Stored.")


def _rec601_gray(rgb: np.ndarray) -> np.ndarray:
    """Exact integer Rec. 601 luma; a gray RGB image maps back to itself."""

    wide = rgb.astype(np.uint32)
    return ((299 * wide[..., 0] + 587 * wide[..., 1] + 114 * wide[..., 2] + 500) // 1000).astype(np.uint8)


def load_image_bytes(data: bytes, *, require_png: bool = False) -> MedicalImage:
    """Decode one lossless PNG/BMP/TIFF to a single grayscale channel.

    Colour inputs are converted to grayscale; 16-bit grayscale is kept at full
    depth. JPEG and any other lossy or multi-frame container is rejected.
    """

    if not data:
        raise ImageValidationError("Berkas citra kosong.")
    try:
        with Image.open(io.BytesIO(data)) as opened:
            source_format = (opened.format or "").upper()
            if source_format in {"JPEG", "MPO", "JPEG2000", "WEBP"}:
                raise ImageValidationError(
                    "Format lossy (JPEG/WebP) ditolak: kompresi lossy merusak payload LSB. "
                    "Gunakan PNG, BMP, TIFF, atau DICOM."
                )
            if require_png and source_format != "PNG":
                raise ImageValidationError("Citra stego harus berupa PNG lossless atau DICOM.")
            if source_format not in SUPPORTED_INPUT_FORMATS:
                raise ImageValidationError("Hanya PNG, BMP, TIFF, atau DICOM yang didukung.")
            if getattr(opened, "n_frames", 1) != 1:
                raise ImageValidationError("Citra multi-frame tidak didukung.")
            width, height = opened.size
            if width * height > MAX_IMAGE_PIXELS:
                raise ImageValidationError("Ukuran citra melebihi batas aman prototipe.")
            opened.load()
            mode = opened.mode
            converted = False
            if mode == "L":
                pixels = np.asarray(opened, dtype=np.uint8).copy()
            elif mode in _SIXTEEN_BIT_MODES:
                raw = np.asarray(opened)
                if raw.min() < 0 or raw.max() > 0xFFFF:
                    raise ImageValidationError("Citra 32-bit tidak didukung.")
                pixels = raw.astype(np.uint16)
            elif mode in _COLOUR_MODES:
                pixels = _rec601_gray(np.asarray(opened.convert("RGB"), dtype=np.uint8))
                converted = True
            else:
                raise ImageValidationError(f"Mode citra '{mode}' tidak didukung.")
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ImageValidationError("Berkas bukan citra yang dapat dibaca.") from exc
    image = MedicalImage(
        pixels=pixels,
        bits_stored=pixels.dtype.itemsize * 8,
        source_format=source_format,
        source_size_bytes=len(data),
        converted_to_grayscale=converted,
    )
    validate_medical_image(image)
    return image


def png_bytes(image: MedicalImage) -> bytes:
    """Serialize as lossless grayscale PNG (8-bit ``L`` or 16-bit ``I;16``)."""

    validate_medical_image(image)
    output = io.BytesIO()
    Image.fromarray(np.ascontiguousarray(image.pixels)).save(output, format=STEGO_OUTPUT_FORMAT, optimize=False)
    return output.getvalue()


def image_metadata(image: MedicalImage) -> dict[str, int | str]:
    validate_medical_image(image)
    return {
        "width": image.width,
        "height": image.height,
        "pixels": image.width * image.height,
        "bits_allocated": image.pixels.dtype.itemsize * 8,
        "bits_stored": image.bits_stored,
        "photometric": "MONOCHROME1" if image.inverted else "MONOCHROME2",
        "source_format": image.source_format,
    }
