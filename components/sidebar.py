"""Navigation and local-session controls."""

from __future__ import annotations

PAGES = ("Dashboard", "Encode", "Decode", "Analisis citra", "Evaluasi")
DISCLAIMER = (
    "Prototipe akademik, bukan sistem klinis. Gunakan hanya dataset publik ter-de-identifikasi "
    "atau data sintetis."
)


def render_sidebar(st) -> str:
    """Render navigation without placing sensitive values in widget state."""

    with st.sidebar:
        st.title("MedCrypt v2")
        st.caption("Ekspertise radiologi terenkripsi di dalam foto toraks")
        page = st.radio("Halaman", PAGES)
        st.divider()
        st.warning(DISCLAIMER)
        if st.button("Hapus sesi lokal", width="stretch"):
            st.session_state.clear()
            st.rerun()
        st.caption("Data pasien, password, kunci, dan citra hanya berada di memori sesi ini.")
    return page


def render_disclaimer(st) -> None:
    """Show the non-clinical disclaimer; called at the top of every page."""

    st.caption(f"⚠️ {DISCLAIMER}")
