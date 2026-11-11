"""Side-by-side original / stego / difference / mask panels."""

from __future__ import annotations

from components.image_preview import difference_map, mask_overlay, to_display
from core.roi import RoiMask
from services.image_service import MedicalImage


def render_comparison(st, original: MedicalImage, stego: MedicalImage, mask: RoiMask) -> None:
    first, second, third, fourth = st.columns(4)
    with first:
        st.image(to_display(original), clamp=True, width="stretch")
        st.caption("Citra asli")
    with second:
        st.image(to_display(stego), clamp=True, width="stretch")
        st.caption("Citra stego")
    with third:
        st.image(difference_map(original, stego), clamp=True, width="stretch")
        st.caption("Difference map (putih = piksel berubah ±1)")
    with fourth:
        st.image(mask_overlay(original, mask), clamp=True, width="stretch")
        st.caption("Overlay mask: hijau ROI · biru RONI · jingga marker")
