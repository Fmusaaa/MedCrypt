"""Presentation helpers for the radiology expertise record (PRD F2)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from core.payload import MODALITIES, POSITIONS, PROJECTIONS

LABELS: dict[str, str] = {
    "patient_name": "Nama pasien",
    "birth_date": "Tanggal lahir",
    "sex": "Jenis kelamin",
    "medical_record_number": "No. rekam medis",
    "accession_number": "Accession Number",
    "modality": "Modalitas",
    "projection": "Proyeksi",
    "position": "Posisi",
    "kv": "kV",
    "mas": "mAs",
    "clinical_info": "Klinis",
    "description": "Deskripsi",
    "impression": "Kesan",
    "icd10": "ICD-10",
}
_SEX_LABELS = {"": "Tidak diisi", "L": "Laki-laki", "P": "Perempuan"}
_PROJECTION_LABELS = {"PA": "PA", "AP": "AP", "LATERAL": "Lateral", "RLD": "RLD (right lateral decubitus)"}
_POSITION_LABELS = {"ERECT": "Erect", "SUPINE": "Supine", "DECUBITUS": "Decubitus"}


def _index(options: tuple[str, ...], value: str) -> int:
    return options.index(value) if value in options else 0


def render_expertise_fields(st, defaults: Mapping[str, Any]) -> dict[str, Any]:
    """Draw the expertise inputs inside an open ``st.form`` and return raw values."""

    st.markdown("**Identitas (sintetis atau ter-de-identifikasi)**")
    first, second, third = st.columns(3)
    patient_name = first.text_input("Nama pasien *", value=defaults.get("patient_name", ""), placeholder="Pasien Sintetis 01")
    medical_record_number = second.text_input("No. rekam medis *", value=defaults.get("medical_record_number", ""), placeholder="RM-000123")
    accession_number = third.text_input("Accession Number", value=defaults.get("accession_number", ""), placeholder="ACC-2026-0001")
    first, second = st.columns(2)
    birth_date = first.text_input("Tanggal lahir (YYYY-MM-DD)", value=defaults.get("birth_date", ""), placeholder="1980-01-31")
    sex_options = tuple(_SEX_LABELS)
    sex = second.selectbox("Jenis kelamin", sex_options, index=_index(sex_options, defaults.get("sex", "")), format_func=_SEX_LABELS.__getitem__)

    st.markdown("**Pemeriksaan**")
    first, second, third = st.columns(3)
    modality = first.selectbox("Modalitas", MODALITIES, index=_index(MODALITIES, defaults.get("modality", "DX")))
    projection = second.selectbox("Proyeksi", PROJECTIONS, index=_index(PROJECTIONS, defaults.get("projection", "PA")), format_func=_PROJECTION_LABELS.__getitem__)
    position = third.selectbox("Posisi", POSITIONS, index=_index(POSITIONS, defaults.get("position", "ERECT")), format_func=_POSITION_LABELS.__getitem__)
    first, second, third = st.columns(3)
    kv = first.text_input("kV", value=defaults.get("kv", ""), placeholder="120")
    mas = second.text_input("mAs", value=defaults.get("mas", ""), placeholder="3.2")
    icd10 = third.text_input("ICD-10", value=defaults.get("icd10", ""), placeholder="R91")

    st.markdown("**Ekspertise**")
    clinical_info = st.text_area("Klinis", value=defaults.get("clinical_info", ""), height=68, placeholder="Batuk kronis, curiga massa paru.")
    description = st.text_area(
        "Deskripsi",
        value=defaults.get("description", ""),
        height=120,
        placeholder="Cor tidak membesar. Tampak opasitas radioopak bulat berbatas tegas di lapangan tengah paru kanan…",
    )
    impression = st.text_area("Kesan", value=defaults.get("impression", ""), height=68, placeholder="Nodul paru kanan, saran CT toraks.")
    return {
        "patient_name": patient_name,
        "birth_date": birth_date,
        "sex": sex,
        "medical_record_number": medical_record_number,
        "accession_number": accession_number,
        "modality": modality,
        "projection": projection,
        "position": position,
        "kv": kv,
        "mas": mas,
        "clinical_info": clinical_info,
        "description": description,
        "impression": impression,
        "icd10": icd10,
    }


def expertise_rows(expertise: Mapping[str, Any]) -> dict[str, list[str]]:
    """Table-ready label/value columns for a recovered expertise record."""

    values: list[str] = []
    for field in LABELS:
        value = expertise.get(field)
        if field == "sex":
            value = _SEX_LABELS.get(str(value or ""), "")
        values.append("—" if value in (None, "") else str(value))
    return {"Field": list(LABELS.values()), "Nilai": values}


def defaults_from_dicom(identity: Mapping[str, str], acquisition: Mapping[str, str]) -> dict[str, str]:
    """Map DICOM header values to form defaults; nothing is stored or logged."""

    birth = identity.get("PatientBirthDate", "")
    view = acquisition.get("view_position", "").upper()
    projection = {"PA": "PA", "AP": "AP", "LL": "LATERAL", "RL": "LATERAL", "LATERAL": "LATERAL"}.get(view, "PA")
    modality = acquisition.get("modality", "").upper()
    return {
        "patient_name": identity.get("PatientName", "").replace("^", " ").strip(),
        "medical_record_number": identity.get("PatientID", ""),
        "accession_number": identity.get("AccessionNumber", ""),
        "birth_date": f"{birth[:4]}-{birth[4:6]}-{birth[6:8]}" if len(birth) == 8 and birth.isdigit() else "",
        "sex": {"M": "L", "F": "P"}.get(identity.get("PatientSex", "").upper(), ""),
        "modality": modality if modality in MODALITIES else "DX",
        "projection": projection,
        "kv": acquisition.get("kvp", ""),
        "mas": acquisition.get("exposure", ""),
    }
