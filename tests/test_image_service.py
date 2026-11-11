from __future__ import annotations

import io

import numpy as np
import pytest
from PIL import Image

from core.errors import ImageValidationError
from services.image_service import MedicalImage, image_metadata, load_image_bytes, png_bytes, validate_medical_image


def _encode(array: np.ndarray, image_format: str, **options) -> bytes:
    buffer = io.BytesIO()
    Image.fromarray(array).save(buffer, format=image_format, **options)
    return buffer.getvalue()


def test_grayscale_png_bmp_and_tiff_load_unchanged(phantom) -> None:
    for image_format in ("PNG", "BMP", "TIFF"):
        loaded = load_image_bytes(_encode(phantom.pixels, image_format))
        assert loaded.source_format == image_format
        assert loaded.bits_stored == 8 and not loaded.converted_to_grayscale
        assert np.array_equal(loaded.pixels, phantom.pixels)


def test_colour_input_is_converted_to_one_grayscale_channel(phantom) -> None:
    gray_as_rgb = np.repeat(phantom.pixels[..., None], 3, axis=2)
    alpha = np.full((*phantom.pixels.shape, 1), 200, dtype=np.uint8)
    for array in (gray_as_rgb, np.concatenate((gray_as_rgb, alpha), axis=2)):
        loaded = load_image_bytes(_encode(array, "PNG"))
        assert loaded.pixels.ndim == 2 and loaded.converted_to_grayscale
        assert np.array_equal(loaded.pixels, phantom.pixels), "R=G=B must map back to itself"

    colour = np.zeros((40, 40, 3), dtype=np.uint8)
    colour[..., 0] = 255
    assert int(load_image_bytes(_encode(colour, "PNG")).pixels[0, 0]) == 76


def test_sixteen_bit_png_round_trip() -> None:
    pixels = ((np.arange(64 * 64, dtype=np.uint32).reshape(64, 64) * 13) % 65536).astype(np.uint16)
    image = MedicalImage(pixels, bits_stored=16)
    loaded = load_image_bytes(png_bytes(image), require_png=True)

    assert loaded.pixels.dtype == np.uint16 and loaded.bits_stored == 16
    assert np.array_equal(loaded.pixels, pixels)


def test_png_output_is_lossless_and_reports_metadata(phantom) -> None:
    image = MedicalImage(phantom.pixels)
    assert np.array_equal(load_image_bytes(png_bytes(image)).pixels, phantom.pixels)
    metadata = image_metadata(image)
    assert metadata["width"] == metadata["height"] == 256 and metadata["photometric"] == "MONOCHROME2"


def test_jpeg_and_other_lossy_inputs_are_rejected(phantom) -> None:
    with pytest.raises(ImageValidationError, match="lossy"):
        load_image_bytes(_encode(phantom.pixels, "JPEG", quality=95))
    with pytest.raises(ImageValidationError):
        load_image_bytes(_encode(phantom.pixels, "WEBP", lossless=True))
    with pytest.raises(ImageValidationError):
        load_image_bytes(_encode(phantom.pixels, "GIF"))


def test_stego_upload_must_be_png(phantom) -> None:
    with pytest.raises(ImageValidationError):
        load_image_bytes(_encode(phantom.pixels, "BMP"), require_png=True)
    with pytest.raises(ImageValidationError):
        load_image_bytes(_encode(phantom.pixels, "TIFF"), require_png=True)


def test_unreadable_empty_small_and_multiframe_inputs_are_rejected(phantom) -> None:
    for data in (b"", b"bukan citra sama sekali"):
        with pytest.raises(ImageValidationError):
            load_image_bytes(data)
    with pytest.raises(ImageValidationError):
        load_image_bytes(_encode(np.zeros((8, 8), dtype=np.uint8), "PNG"))
    frames = [Image.fromarray(phantom.pixels), Image.fromarray(phantom.pixels)]
    buffer = io.BytesIO()
    frames[0].save(buffer, format="TIFF", save_all=True, append_images=frames[1:])
    with pytest.raises(ImageValidationError):
        load_image_bytes(buffer.getvalue())


def test_validation_rejects_wrong_layout_depth_and_range() -> None:
    with pytest.raises(ImageValidationError):
        validate_medical_image(MedicalImage(np.zeros((64, 64, 3), dtype=np.uint8)))
    with pytest.raises(ImageValidationError):
        validate_medical_image(MedicalImage(np.zeros((64, 64), dtype=np.float32)))
    with pytest.raises(ImageValidationError):
        validate_medical_image(MedicalImage(np.zeros((64, 64), dtype=np.uint8), bits_stored=12))
    with pytest.raises(ImageValidationError):
        validate_medical_image(MedicalImage(np.full((64, 64), 5000, dtype=np.uint16), bits_stored=12))
    with pytest.raises(ImageValidationError):
        validate_medical_image(MedicalImage(np.zeros((5000, 5000), dtype=np.uint8)))
