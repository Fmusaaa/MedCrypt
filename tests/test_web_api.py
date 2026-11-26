from __future__ import annotations

import base64
import io
import warnings

import numpy as np
import pydicom
import pytest
from PIL import Image

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from fastapi.testclient import TestClient

from web.api import MAX_REQUEST_BYTES, create_app

PASSWORD = "kata-sandi-uji-2026"
EXPERTISE = {
    "patient_name": "Pasien Sintetis 01",
    "medical_record_number": "RM-000123",
    "projection": "PA",
    "impression": "Nodul paru kanan.",
    "icd10": "R91",
}


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(create_app(serve_frontend=False))


def _file(data: bytes, name: str = "citra.png") -> dict[str, str]:
    return {"name": name, "data_b64": base64.b64encode(data).decode("ascii")}


@pytest.fixture(scope="module")
def sample_png(client) -> bytes:
    response = client.get("/api/samples/png", params={"seed": 3})
    assert response.status_code == 200 and response.headers["content-type"] == "image/png"
    return response.content


@pytest.fixture(scope="module")
def encoded(client, sample_png) -> dict:
    response = client.post(
        "/api/encode",
        json={"file": _file(sample_png), "expertise": EXPERTISE, "password": PASSWORD, "mask_approved": True},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_meta_describes_the_protocol(client) -> None:
    body = client.get("/api/meta").json()
    assert body["protocol_version"] == 2 and body["header_bytes"] == 38 and body["min_password_chars"] == 12
    assert body["choices"]["projection"] == ["PA", "AP", "LATERAL", "RLD"]
    assert set(body["configurations"]) == {"A", "B", "C", "D"}


def test_inspect_returns_mask_capacity_and_previews(client, sample_png) -> None:
    body = client.post("/api/inspect", json={"file": _file(sample_png)}).json()
    assert body["image"]["width"] == 512 and body["image"]["bits_stored"] == 8
    assert body["capacity_bytes"] == (body["mask"]["roni_pixels"] - 304) // 8
    assert 0 < body["mask"]["roni_percent"] < 60 and body["mask"]["marker_pixels"] > 0
    for key in ("preview_png", "overlay_png"):
        assert Image.open(io.BytesIO(base64.b64decode(body[key]))).size == (512, 512)


def test_encode_decode_round_trip_keeps_roi_identical(client, encoded) -> None:
    metrics = encoded["metrics"]
    assert metrics["roi_pixels_changed"] == 0 and metrics["roi_mse"] == 0
    assert metrics["psnr_db"] > 50 and metrics["ssim"] >= 0.999
    assert encoded["file"]["mime"] == "image/png" and not encoded["deidentified"]
    assert set(encoded["images"]) == {"original_png", "stego_png", "difference_png", "overlay_png"}

    decoded = client.post(
        "/api/decode", json={"file": _file(base64.b64decode(encoded["file"]["data_b64"])), "password": PASSWORD}
    ).json()
    assert decoded["expertise"]["impression"] == "Nodul paru kanan."
    assert decoded["expertise"]["icd10"] == "R91" and decoded["dicom_identity"] == {}


def test_failures_share_one_message_and_never_return_data(client, encoded) -> None:
    stego = base64.b64decode(encoded["file"]["data_b64"])
    pixels = np.asarray(Image.open(io.BytesIO(stego))).copy()
    pixels[256, 256] ^= 1  # inside the body (ROI)
    buffer = io.BytesIO()
    Image.fromarray(pixels).save(buffer, format="PNG")

    wrong = client.post("/api/decode", json={"file": _file(stego), "password": "kata-sandi-yang-salah"})
    tampered = client.post("/api/decode", json={"file": _file(buffer.getvalue()), "password": PASSWORD})

    assert wrong.status_code == tampered.status_code == 400
    assert wrong.json() == tampered.json()
    assert wrong.json()["error"]["code"] == "authentication_failed"
    assert "expertise" not in wrong.text


def test_cover_image_and_jpeg_are_rejected(client, sample_png) -> None:
    cover = client.post("/api/decode", json={"file": _file(sample_png), "password": PASSWORD})
    assert cover.status_code == 400 and cover.json()["error"]["code"] == "not_medcrypt"

    buffer = io.BytesIO()
    Image.open(io.BytesIO(sample_png)).save(buffer, format="JPEG", quality=95)
    jpeg = client.post("/api/inspect", json={"file": _file(buffer.getvalue(), "x.jpg")})
    assert jpeg.status_code == 400 and jpeg.json()["error"]["code"] == "invalid_image"


def test_encode_enforces_approval_password_and_fields(client, sample_png) -> None:
    base = {"file": _file(sample_png), "expertise": EXPERTISE, "password": PASSWORD, "mask_approved": True}
    cases = {
        "mask_not_approved": dict(base, mask_approved=False),
        "invalid_input": dict(base, password="pendek"),
    }
    for code, body in cases.items():
        response = client.post("/api/encode", json=body)
        assert response.status_code == 400 and response.json()["error"]["code"] == code
    bad_field = client.post("/api/encode", json=dict(base, expertise=dict(EXPERTISE, projection="OBLIQUE")))
    assert bad_field.status_code == 400 and "projection" in bad_field.json()["error"]["message"]


def test_validation_errors_never_echo_the_password(client, sample_png) -> None:
    secret = "rahasia-yang-tidak-boleh-dipantulkan"
    response = client.post(
        "/api/encode",
        json={"file": _file(sample_png), "expertise": EXPERTISE, "password": secret, "mask_approved": "maybe"},
    )
    assert response.status_code == 422
    assert secret not in response.text and "mask_approved" in response.text
    extra = client.post("/api/decode", json={"file": _file(sample_png), "password": secret, "extra": 1})
    assert extra.status_code == 422 and secret not in extra.text


def test_malformed_and_oversized_uploads_are_rejected(client) -> None:
    bad = client.post("/api/inspect", json={"file": {"name": "x", "data_b64": "bukan base64!!"}})
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "invalid_file"
    huge = client.post(
        "/api/inspect",
        content=b"{}",
        headers={"content-type": "application/json", "content-length": str(MAX_REQUEST_BYTES + 1)},
    )
    assert huge.status_code == 413


def test_dicom_sample_is_deidentified_and_identity_recovered(client) -> None:
    dicom_bytes = client.get("/api/samples/dicom", params={"seed": 2}).content
    inspected = client.post("/api/inspect", json={"file": _file(dicom_bytes, "x.dcm")}).json()
    assert inspected["image"]["is_dicom"] and inspected["image"]["bits_stored"] == 12
    assert inspected["form_defaults"]["medical_record_number"] == "RM-SIM-0002"
    assert "PatientName" in inspected["identity_tags_found"]

    expertise = dict(EXPERTISE, **{k: v for k, v in inspected["form_defaults"].items() if v})
    encoded = client.post(
        "/api/encode",
        json={"file": _file(dicom_bytes, "x.dcm"), "expertise": expertise, "password": PASSWORD, "mask_approved": True},
    ).json()
    stego = base64.b64decode(encoded["file"]["data_b64"])
    header = pydicom.dcmread(io.BytesIO(stego))
    assert encoded["deidentified"] and encoded["file"]["name"].endswith(".dcm")
    assert str(header.PatientName) == "" and header.PatientIdentityRemoved == "YES"
    assert b"RM-SIM-0002" not in stego

    decoded = client.post("/api/decode", json={"file": _file(stego, "x.dcm"), "password": PASSWORD}).json()
    assert decoded["dicom_identity"]["PatientID"] == "RM-SIM-0002"


def test_security_headers_and_unknown_routes(client) -> None:
    response = client.get("/api/meta")
    assert "default-src 'self'" in response.headers["content-security-policy"]
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-store"
    assert client.get("/api/tidak-ada").status_code == 404
    assert client.get("/api/samples/gif").status_code == 404


def test_evaluate_runs_the_protocol_on_phantoms(client) -> None:
    response = client.post("/api/evaluate", json={"source": "synthetic", "count": 2, "size": 256, "seed": 5})
    body = response.json()
    assert response.status_code == 200
    assert body["manifest"]["image_count"] == 2
    assert any(check["rq"] == "RQ1" and check["status"] == "pass" for check in body["acceptance"])
    assert body["csv"]["summary"].startswith("config,payload_label")
    assert client.post("/api/evaluate", json={"count": 1}).status_code == 422
    assert client.post("/api/evaluate", json={"source": "files", "files": []}).json()["error"]["code"] == "invalid_input"
