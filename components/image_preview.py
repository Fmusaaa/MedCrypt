"""Display-only image conversions and previews (never used for metrics)."""

from __future__ import annotations

import numpy as np

from core.roi import RoiMask
from services.image_service import MedicalImage, image_metadata

_ROI_TINT = np.array([31.0, 157.0, 138.0])
_RONI_TINT = np.array([64.0, 110.0, 255.0])
_MARKER_TINT = np.array([255.0, 150.0, 0.0])


def to_display(image: MedicalImage) -> np.ndarray:
    """Return an 8-bit view for the screen; the source pixels are untouched."""

    pixels = image.pixels
    if pixels.dtype == np.uint8:
        shown = pixels
    else:
        low, high = np.percentile(pixels, (0.5, 99.5))
        span = max(float(high - low), 1.0)
        shown = np.clip((pixels.astype(np.float64) - low) / span * 255.0, 0, 255).astype(np.uint8)
    return 255 - shown if image.inverted else shown


def mask_overlay(image: MedicalImage, mask: RoiMask) -> np.ndarray:
    """Tint ROI (teal), RONI (blue) and excluded markers (orange) on the image."""

    base = np.repeat(to_display(image)[..., None], 3, axis=2).astype(np.float64)
    for region, tint, weight in (
        (mask.roi, _ROI_TINT, 0.35),
        (mask.roni, _RONI_TINT, 0.50),
        (mask.marker, _MARKER_TINT, 0.60),
    ):
        base[region] = base[region] * (1.0 - weight) + tint * weight
    return base.astype(np.uint8)


def difference_map(original: MedicalImage, stego: MedicalImage) -> np.ndarray:
    """White where a pixel changed; LSB differences are otherwise invisible."""

    return ((original.pixels != stego.pixels).astype(np.uint8)) * 255


def render_image_preview(st, image: MedicalImage, *, title: str) -> None:
    st.subheader(title)
    st.image(to_display(image), clamp=True, width="stretch")
    metadata = image_metadata(image)
    st.caption(
        f"{metadata['width']} × {metadata['height']} px · {metadata['bits_stored']}-bit · "
        f"{metadata['photometric']} · sumber {metadata['source_format']}"
    )


def render_mask_overlay(st, image: MedicalImage, mask: RoiMask, *, title: str = "Mask ROI/RONI") -> None:
    st.subheader(title)
    st.image(mask_overlay(image, mask), clamp=True, width="stretch")
    st.caption(
        "Hijau = ROI (siluet tubuh + paru + margin, tidak disentuh) · biru = RONI (udara luar tubuh, "
        "tempat penyisipan) · jingga = marker/anotasi radioopak yang dikecualikan. "
        "Mask ini kandidat hasil komputasi, bukan penilaian klinis."
    )
