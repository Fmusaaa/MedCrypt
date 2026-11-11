"""UI-facing orchestration of measured embedding metrics."""

from __future__ import annotations

from typing import Any

from config import HEADER_BITS
from core.roi import RoiMask
from evaluation.metrics import bits_per_pixel, changed_pixels, mse, psnr, region_mse, ssim
from evaluation.steganalysis import chi_square_attack, chi_square_max_prefix, rs_analysis
from services.image_service import MedicalImage


def evaluate_embedding(
    original: MedicalImage,
    stego: MedicalImage,
    mask: RoiMask,
    *,
    body_bytes: int,
    body_capacity_bytes: int,
    processing_seconds: float,
    kdf_seconds: float,
) -> dict[str, Any]:
    """Measure one encode from its actual original and stego pixels."""

    before, after = original.pixels, stego.pixels
    data_range = float(original.max_value)
    embedded_bits = body_bytes * 8 + HEADER_BITS
    return {
        "mse": mse(before, after),
        "psnr_db": psnr(before, after, data_range),
        "ssim": ssim(before, after, data_range),
        "roi_mse": region_mse(before, after, mask.roi),
        "roi_pixels_changed": changed_pixels(before, after, mask.roi),
        "non_roni_pixels_changed": changed_pixels(before, after, ~mask.roni),
        "pixels_changed": changed_pixels(before, after),
        "roi_coverage_percent": mask.roi_coverage_percent,
        "roni_percent": mask.roni_percent,
        "roni_pixels": mask.roni_pixel_count,
        "body_bytes": body_bytes,
        "body_capacity_bytes": body_capacity_bytes,
        "embedding_rate_percent": 100.0 * body_bytes / body_capacity_bytes if body_capacity_bytes else 0.0,
        "bpp": bits_per_pixel(embedded_bits, before.size),
        "processing_seconds": processing_seconds,
        "kdf_seconds": kdf_seconds,
        "chi2_p_cover": chi_square_attack(before).p_embedding,
        "chi2_p_stego": chi_square_attack(after).p_embedding,
        "chi2_prefix_cover": chi_square_max_prefix(before),
        "chi2_prefix_stego": chi_square_max_prefix(after),
        "rs_rate_cover": rs_analysis(before).estimated_rate,
        "rs_rate_stego": rs_analysis(after).estimated_rate,
    }
