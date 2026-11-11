"""Streamlit entry point for the MedCrypt v2 academic prototype.

This module only composes pages. Cryptography, masking, embedding and metrics
live in ``core/``, ``services/`` and ``evaluation/``.
"""

from __future__ import annotations

import math
from typing import Any

import streamlit as st

from components.comparison import render_comparison
from components.expertise_form import defaults_from_dicom, expertise_rows, render_expertise_fields
from components.image_preview import render_image_preview, render_mask_overlay
from components.sidebar import render_disclaimer, render_sidebar
from config import HEADER_BITS, MIN_PASSWORD_CHARS
from core.errors import MedCryptError
from evaluation.dataset import DatasetItem, synthetic_dataset
from evaluation.plots import auc_figure, capacity_figure, psnr_figure, roi_changed_figure
from evaluation.protocol import CONFIGURATION_LABELS, ProtocolSettings, rows_to_csv, run_protocol
from services.decode_service import decode_stego_bytes
from services.demo_service import synthetic_chest_phantom, synthetic_dicom_bytes
from services.dicom_io import DicomImage, is_dicom, read_dicom, write_stego_dicom
from services.encode_service import encode_expertise, inspect_capacity
from services.evaluation_service import evaluate_embedding
from services.image_service import MedicalImage, load_image_bytes, png_bytes

st.set_page_config(page_title="MedCrypt v2", page_icon="🔒", layout="wide")

_SYNTHETIC = "Fantom toraks sintetis"
_SYNTHETIC_DICOM = "Fantom DICOM 12-bit sintetis"
_UPLOAD = "Unggah foto toraks"


def _initialize_state() -> None:
    st.session_state.setdefault("encoding_count", 0)
    st.session_state.setdefault("decoding_count", 0)


def _show_error(error: Exception) -> None:
    """Report a failure without exposing internals or sensitive values."""

    if isinstance(error, (MedCryptError, ValueError)):
        # Domain errors are written to be shown; authentication failures use
        # one fixed sentence that never states which check failed.
        st.error(str(error))
    else:
        st.error("MedCrypt tidak dapat menyelesaikan operasi ini dengan aman.")


def _psnr_text(value: float) -> str:
    return "∞" if math.isinf(value) else f"{value:.2f} dB"


# --- Dashboard ---------------------------------------------------------------


def render_dashboard() -> None:
    st.title("MedCrypt v2")
    render_disclaimer(st)
    st.write(
        "MedCrypt mengenkripsi ekspertise radiologi dengan **AES-256-GCM**, lalu menyisipkannya ke foto "
        "toraks **hanya di udara luar tubuh (RONI)**. Area diagnostik — paru, mediastinum, pleura, dan "
        "tulang toraks — identik bit-per-bit dengan citra asli, dan setiap manipulasi citra membuat "
        "dekripsi ditolak."
    )
    first, second, third = st.columns(3)
    first.metric("Encode pada sesi ini", st.session_state["encoding_count"])
    second.metric("Decode pada sesi ini", st.session_state["decoding_count"])
    third.metric("Keluaran", "PNG lossless / DICOM")

    st.subheader("Alur encrypt-then-embed")
    st.markdown(
        "1. **Ekspertise** → JSON → kompresi zlib → AES-256-GCM (kunci dari Argon2id + HKDF-SHA256).\n"
        "2. **Citra** → bit atas piksel → Otsu → siluet tubuh → isi lubang (paru) → dilasi margin → "
        "RONI = udara luar tubuh tanpa marker R/L.\n"
        "3. **Sidik jari citra** (SHA-256) menjadi AAD: payload terikat pada citranya sendiri.\n"
        "4. **Penyisipan LSB-1**: header publik 38 byte di posisi raster RONI, body terenkripsi di "
        "posisi acak Fisher–Yates berbasis kunci."
    )
    st.subheader("Parameter keamanan")
    st.dataframe(
        {
            "Komponen": ["KDF password", "Pemisahan kunci", "Enkripsi", "AAD", "Steganografi", "Posisi body"],
            "Pilihan": [
                "Argon2id, salt acak 16 B, 64 MiB, t = 3, p = 1",
                "HKDF-SHA256: medcrypt/v2/aead dan medcrypt/v2/perm",
                "AES-256-GCM, nonce acak 12 B, tag 16 B",
                "SHA-256 sidik jari citra + header publik",
                "LSB-1, satu kanal grayscale, ±1 level intensitas",
                "Fisher–Yates dengan CSPRNG HMAC-SHA256",
            ],
        },
        hide_index=True,
        width="stretch",
    )
    st.info(
        "Keterbatasan: LSB bersifat fragile. Payload hilang setelah kompresi JPEG, resize, crop, atau "
        "derau — tetapi kerusakan itu selalu terdeteksi dan tidak pernah menghasilkan data yang salah. "
        "Mask anatomi adalah kandidat komputasi yang wajib diperiksa secara visual, bukan penilaian klinis."
    )


# --- Encode ------------------------------------------------------------------


def _load_upload(data: bytes) -> tuple[MedicalImage, DicomImage | None]:
    if is_dicom(data):
        dicom = read_dicom(data)
        return dicom.image, dicom
    return load_image_bytes(data), None


def _select_cover() -> tuple[MedicalImage, DicomImage | None] | None:
    source = st.radio("Sumber citra", (_SYNTHETIC, _SYNTHETIC_DICOM, _UPLOAD), horizontal=True)
    if source != _UPLOAD:
        seed = int(st.number_input("Seed fantom", min_value=0, max_value=9999, value=0, step=1))
        st.info("Fantom geometris: tidak memuat data pasien maupun anatomi nyata.")
        if source == _SYNTHETIC_DICOM:
            dicom = read_dicom(synthetic_dicom_bytes(512, seed=seed))
            return dicom.image, dicom
        return MedicalImage(synthetic_chest_phantom(512, seed=seed).pixels, source_format="SYNTHETIC"), None
    uploaded = st.file_uploader(
        "Foto toraks (PNG, BMP, TIFF, atau DICOM)", type=["png", "bmp", "tif", "tiff", "dcm"], key="encode_upload"
    )
    if uploaded is None:
        st.info("Unggah citra lossless untuk memulai. JPEG ditolak.")
        return None
    try:
        return _load_upload(uploaded.getvalue())
    except Exception as error:
        _show_error(error)
        return None


def _render_last_encode() -> None:
    stored = st.session_state.get("last_encode")
    if not stored:
        return
    st.divider()
    st.subheader("Hasil encode terakhir")
    metrics = stored["metrics"]
    first, second, third, fourth = st.columns(4)
    first.metric("PSNR", _psnr_text(metrics["psnr_db"]))
    second.metric("SSIM", f"{metrics['ssim']:.6f}")
    third.metric("MSE ROI", f"{metrics['roi_mse']:.6f}")
    fourth.metric("Piksel ROI berubah", f"{metrics['roi_pixels_changed']:,}")
    if stored["deidentified"]:
        st.caption("Header DICOM telah di-de-identifikasi: tag identitas dipindahkan ke payload terenkripsi.")
    st.download_button(
        f"Unduh {stored['file_name']}",
        data=stored["file_bytes"],
        file_name=stored["file_name"],
        mime=stored["mime"],
        type="primary",
    )
    render_comparison(st, stored["original"], stored["stego"], stored["mask"])


def render_encode() -> None:
    st.title("Encode — enkripsi dan sisipkan ekspertise")
    render_disclaimer(st)
    selected = _select_cover()
    if selected is None:
        _render_last_encode()
        return
    image, dicom = selected
    try:
        preview = inspect_capacity(image)
    except Exception as error:
        _show_error(error)
        return

    image_column, mask_column = st.columns(2)
    with image_column:
        render_image_preview(st, image, title="Citra asli")
        if image.converted_to_grayscale:
            st.caption("Citra berwarna dikonversi ke grayscale satu kanal sebelum diproses.")
    with mask_column:
        render_mask_overlay(st, image, preview.mask)
    first, second, third, fourth = st.columns(4)
    first.metric("Cakupan ROI", f"{preview.mask.roi_coverage_percent:.1f}%")
    second.metric("RONI", f"{preview.mask.roni_percent:.1f}%")
    third.metric("Piksel RONI", f"{preview.roni_pixels:,}")
    fourth.metric("Kapasitas body", f"{preview.body_capacity_bytes:,} B")
    st.caption(
        f"Kapasitas = (piksel RONI − {HEADER_BITS}) / 8. Header publik 38 byte menempati "
        f"{HEADER_BITS} piksel RONI pertama dalam urutan raster."
    )
    if preview.body_capacity_bytes == 0:
        st.error(
            "RONI citra ini terlalu kecil untuk payload. Ini terjadi pada kolimasi sempit atau bila "
            "siluet tubuh tidak terdeteksi."
        )
        _render_last_encode()
        return

    defaults = defaults_from_dicom(dicom.identity, dicom.acquisition) if dicom else {}
    with st.form("encode_form", clear_on_submit=True):
        st.subheader("Form ekspertise radiologi")
        expertise = render_expertise_fields(st, defaults)
        first, second = st.columns(2)
        password = first.text_input(f"Password enkripsi * (minimal {MIN_PASSWORD_CHARS} karakter)", type="password")
        password_repeat = second.text_input("Ulangi password *", type="password")
        reviewed = st.checkbox(
            "Saya sudah memeriksa overlay mask: seluruh anatomi berada di ROI dan RONI hanya udara luar tubuh."
        )
        submitted = st.form_submit_button("Enkripsi dan sisipkan", type="primary")

    if submitted:
        if password != password_repeat:
            st.error("Konfirmasi password tidak sama.")
        else:
            try:
                with st.spinner("Mengenkripsi dan menyisipkan ke RONI…"):
                    result = encode_expertise(
                        image,
                        expertise,
                        password,
                        mask_approved=reviewed,
                        dicom_identity=dicom.identity if dicom else None,
                    )
                    metrics = evaluate_embedding(
                        image,
                        result.stego,
                        result.mask,
                        body_bytes=result.body_bytes,
                        body_capacity_bytes=result.body_capacity_bytes,
                        processing_seconds=result.processing_seconds,
                        kdf_seconds=result.kdf_seconds,
                    )
                    if dicom is not None:
                        file_bytes = write_stego_dicom(dicom, result.stego, deidentify=True)
                        file_name, mime = "medcrypt_stego.dcm", "application/dicom"
                    else:
                        file_bytes = png_bytes(result.stego)
                        file_name, mime = "medcrypt_stego.png", "image/png"
            except Exception as error:
                _show_error(error)
            else:
                # Only non-secret artifacts are kept; never password or plaintext.
                metrics["cover_file_bytes"] = image.source_size_bytes or len(png_bytes(image))
                metrics["stego_file_bytes"] = len(file_bytes)
                st.session_state["last_encode"] = {
                    "original": image,
                    "stego": result.stego,
                    "mask": result.mask,
                    "metrics": metrics,
                    "file_bytes": file_bytes,
                    "file_name": file_name,
                    "mime": mime,
                    "deidentified": dicom is not None,
                }
                st.session_state["encoding_count"] += 1
                st.success("Payload terautentikasi berhasil disisipkan. ROI tidak berubah satu bit pun.")
    _render_last_encode()


# --- Decode ------------------------------------------------------------------


def render_decode() -> None:
    st.title("Decode — ekstraksi dan dekripsi")
    render_disclaimer(st)
    st.caption("Password salah atau citra yang berubah tidak pernah menghasilkan data sebagian.")
    with st.form("decode_form", clear_on_submit=True):
        uploaded = st.file_uploader("Citra stego (PNG atau DICOM)", type=["png", "dcm"], key="decode_upload")
        password = st.text_input("Password dekripsi", type="password")
        submitted = st.form_submit_button("Ekstrak dan dekripsi", type="primary")
    if not submitted:
        return
    if uploaded is None or not password:
        st.warning("Unggah citra stego dan isi password.")
        return
    try:
        with st.spinner("Mengautentikasi dan mendekripsi…"):
            result = decode_stego_bytes(uploaded.getvalue(), password)
    except Exception as error:
        _show_error(error)
        return
    st.session_state["decoding_count"] += 1
    st.success("Payload terautentikasi. Citra dan data terbukti tidak berubah sejak di-encode.")
    st.subheader("Ekspertise radiologi")
    st.dataframe(expertise_rows(result.expertise), hide_index=True, width="stretch")
    if result.dicom_identity:
        st.subheader("Identitas dari header DICOM asal")
        st.dataframe(
            {"Tag": list(result.dicom_identity), "Nilai": list(result.dicom_identity.values())},
            hide_index=True,
            width="stretch",
        )
    first, second, third = st.columns(3)
    first.metric("Waktu proses (tanpa KDF)", f"{result.processing_seconds:.3f} s")
    second.metric("Waktu KDF", f"{result.kdf_seconds:.3f} s")
    third.metric("Body terenkripsi", f"{result.body_bytes:,} B")
    st.caption(f"Cap waktu payload: {result.created_at}")


# --- Image analysis ----------------------------------------------------------


def render_analysis() -> None:
    st.title("Analisis citra")
    render_disclaimer(st)
    stored = st.session_state.get("last_encode")
    if not stored:
        st.info("Lakukan encode pada sesi ini untuk melihat perbandingan asli dan stego.")
        return
    metrics: dict[str, Any] = stored["metrics"]
    render_comparison(st, stored["original"], stored["stego"], stored["mask"])

    first, second, third, fourth, fifth = st.columns(5)
    first.metric("PSNR", _psnr_text(metrics["psnr_db"]))
    second.metric("SSIM", f"{metrics['ssim']:.6f}")
    third.metric("MSE ROI", f"{metrics['roi_mse']:.6f}")
    fourth.metric("Cakupan ROI", f"{metrics['roi_coverage_percent']:.1f}%")
    fifth.metric("Kapasitas body", f"{metrics['body_capacity_bytes']:,} B")

    st.subheader("Nilai terukur")
    st.dataframe(
        {
            "Ukuran": [
                "MSE seluruh citra",
                "Piksel berubah (seluruh citra)",
                "Piksel berubah di ROI",
                "Piksel berubah di luar RONI",
                "RONI",
                "Body terenkripsi",
                "Pemakaian kapasitas",
                "Bit per piksel",
                "Waktu encode (tanpa KDF)",
                "Waktu KDF",
                "Ukuran berkas asal",
                "Ukuran berkas stego",
            ],
            "Nilai": [
                f"{metrics['mse']:.8f}",
                f"{metrics['pixels_changed']:,}",
                f"{metrics['roi_pixels_changed']:,}",
                f"{metrics['non_roni_pixels_changed']:,}",
                f"{metrics['roni_pixels']:,} piksel ({metrics['roni_percent']:.1f}%)",
                f"{metrics['body_bytes']:,} B",
                f"{metrics['embedding_rate_percent']:.3f}%",
                f"{metrics['bpp']:.6f}",
                f"{metrics['processing_seconds']:.3f} s",
                f"{metrics['kdf_seconds']:.3f} s",
                f"{metrics['cover_file_bytes']:,} B",
                f"{metrics['stego_file_bytes']:,} B",
            ],
        },
        hide_index=True,
        width="stretch",
    )
    st.subheader("Steganalisis (asli vs stego)")
    st.dataframe(
        {
            "Uji": ["Chi-square, seluruh citra (p)", "Chi-square, prefiks raster maksimum (p)", "RS, estimasi laju penyisipan"],
            "Citra asli": [
                f"{metrics['chi2_p_cover']:.6f}",
                f"{metrics['chi2_prefix_cover']:.6f}",
                f"{metrics['rs_rate_cover']:+.5f}",
            ],
            "Citra stego": [
                f"{metrics['chi2_p_stego']:.6f}",
                f"{metrics['chi2_prefix_stego']:.6f}",
                f"{metrics['rs_rate_stego']:+.5f}",
            ],
        },
        hide_index=True,
        width="stretch",
    )
    st.caption(
        "Chi-square (Westfeld–Pfitzmann) dan RS (Fridrich dkk.) adalah alat ukur klasik, bukan bukti "
        "bahwa citra tidak terdeteksi oleh steganalisis modern."
    )


# --- Evaluation --------------------------------------------------------------


def _uploaded_items(files) -> list[DatasetItem]:
    items = []
    for uploaded in files:
        image, _ = _load_upload(uploaded.getvalue())
        items.append(DatasetItem(image_id=uploaded.name, image=image, group="uploaded"))
    return items


def render_evaluation() -> None:
    st.title("Evaluasi batch")
    render_disclaimer(st)
    st.write(
        "Menjalankan protokol evaluasi pada sekumpulan citra dan membandingkan empat konfigurasi. "
        "Semua angka diukur dari citra yang benar-benar di-encode pada eksekusi ini."
    )
    st.dataframe(
        {"Kode": list(CONFIGURATION_LABELS), "Mask dan urutan posisi": list(CONFIGURATION_LABELS.values())},
        hide_index=True,
        width="stretch",
    )
    with st.form("evaluation_form"):
        source = st.radio("Dataset", (_SYNTHETIC, "Unggah citra (PNG/BMP/TIFF/DICOM)"), horizontal=True)
        first, second, third = st.columns(3)
        count = int(first.number_input("Jumlah fantom", min_value=2, max_value=40, value=6))
        seed = int(second.number_input("Seed eksperimen", min_value=0, max_value=999_999, value=2026))
        include_max = third.checkbox("Sertakan payload kapasitas maksimum", value=False)
        files = st.file_uploader(
            "Citra dataset publik ter-de-identifikasi", type=["png", "bmp", "tif", "tiff", "dcm"],
            accept_multiple_files=True, key="evaluation_upload",
        )
        submitted = st.form_submit_button("Jalankan protokol", type="primary")

    if submitted:
        try:
            if source == _SYNTHETIC:
                items: Any = list(synthetic_dataset(count, size=512, seed=seed))
                description = f"synthetic phantoms n={count} size=512 (bukan citra pasien)"
            else:
                items = _uploaded_items(files or [])
                description = f"uploaded images n={len(items)}"
            if len(items) < 2:
                st.warning("Evaluasi membutuhkan minimal dua citra.")
                return
            bar = st.progress(0.0, text="Menyiapkan…")

            def progress(index: int, image_id: str) -> None:
                bar.progress(index / len(items), text=f"Memproses {image_id} ({index + 1}/{len(items)})")

            result = run_protocol(
                items,
                ProtocolSettings(seed=seed, include_max_payload=include_max),
                dataset_description=description,
                progress=progress,
            )
            bar.progress(1.0, text="Selesai")
            st.session_state["evaluation"] = result
        except Exception as error:
            _show_error(error)
            return

    result = st.session_state.get("evaluation")
    if result is None:
        st.info(
            "Untuk dataset besar (misalnya 200 citra NIH ChestX-ray14), jalankan dari terminal: "
            "`python -m evaluation.run_protocol --images <folder> --out results/`."
        )
        return

    if "synthetic" in result.manifest["dataset"]:
        st.warning(
            "Dataset ini fantom sintetis. Hasilnya hanya membuktikan bahwa pipeline berjalan; "
            "bukan hasil untuk naskah jurnal."
        )
    st.subheader("Kriteria penerimaan (konfigurasi D)")
    st.dataframe(
        {
            "RQ": [check["rq"] for check in result.acceptance],
            "Kriteria": [check["criterion"] for check in result.acceptance],
            "Status": [
                {"pass": "✅ lolos", "fail": "❌ tidak lolos", "not_evaluated": "➖ tidak dievaluasi"}[check["status"]]
                for check in result.acceptance
            ],
            "Terukur": [check["measured"] for check in result.acceptance],
        },
        hide_index=True,
        width="stretch",
    )
    st.subheader("Ringkasan per konfigurasi dan ukuran payload")
    st.dataframe(result.summary_rows, hide_index=True, width="stretch")

    first, second = st.columns(2)
    with first:
        st.pyplot(psnr_figure(result), clear_figure=True)
        st.pyplot(auc_figure(result, "rs_asymmetry"), clear_figure=True)
    with second:
        st.pyplot(roi_changed_figure(result), clear_figure=True)
        st.pyplot(capacity_figure(result), clear_figure=True)

    if result.tamper_rows:
        st.subheader("Uji manipulasi dan fragility (RQ4)")
        attacks = sorted({row["attack"] for row in result.tamper_rows})
        st.dataframe(
            {
                "Serangan": attacks,
                "Ditolak": [
                    f"{sum(r['rejected'] for r in result.tamper_rows if r['attack'] == a)}/"
                    f"{sum(1 for r in result.tamper_rows if r['attack'] == a)}"
                    for a in attacks
                ],
            },
            hide_index=True,
            width="stretch",
        )

    st.subheader("Ekspor")
    first, second, third = st.columns(3)
    first.download_button("results.csv", rows_to_csv(result.rows), "medcrypt_results.csv", "text/csv")
    second.download_button("summary.csv", rows_to_csv(result.summary_rows), "medcrypt_summary.csv", "text/csv")
    if result.tamper_rows:
        third.download_button("tamper.csv", rows_to_csv(result.tamper_rows), "medcrypt_tamper.csv", "text/csv")
    st.caption(
        f"Seed {result.manifest['seed']} · profil KDF {result.manifest['kdf_profile']} · "
        f"{result.manifest['image_count']} citra · {result.manifest['dataset']}"
    )


def main() -> None:
    _initialize_state()
    page = render_sidebar(st)
    if page == "Dashboard":
        render_dashboard()
    elif page == "Encode":
        render_encode()
    elif page == "Decode":
        render_decode()
    elif page == "Analisis citra":
        render_analysis()
    else:
        render_evaluation()


if __name__ == "__main__":
    main()
