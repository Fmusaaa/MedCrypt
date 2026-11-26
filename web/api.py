"""FastAPI application exposing MedCrypt v2 to the React UI.

Security properties of this layer:

* Stateless: nothing from a request outlives it; no session, cache, or file.
* Uploads arrive as base64 JSON and are decoded in memory only.
* Request bodies are capped before they are read; KDF-heavy work is limited
  by a semaphore so a burst of requests cannot exhaust memory.
* Validation errors never echo submitted values (passwords included), and
  every authentication failure returns the same fixed message.
* Bound to 127.0.0.1 by default (see ``web.__main__``); not a public service.
"""

from __future__ import annotations

import base64
import binascii
from collections.abc import Awaitable, Callable
from contextlib import contextmanager
import json
from pathlib import Path
import threading
from typing import Any, Iterator

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from components.expertise_form import defaults_from_dicom
from config import HEADER_BITS, HEADER_BYTES, MAX_IMAGE_PIXELS, MIN_PASSWORD_CHARS, PROTOCOL_VERSION
from core.errors import (
    AuthenticationError,
    CorruptedPayloadError,
    DependencyUnavailableError,
    ImageValidationError,
    InsufficientCapacityError,
    MaskApprovalRequiredError,
    MedCryptError,
    UnsupportedPayloadError,
)
from core.key_derivation import PROFILE_STANDARD
from core.payload import MODALITIES, POSITIONS, PROJECTIONS, SEXES
from evaluation.dataset import DatasetItem, synthetic_dataset
from evaluation.protocol import CONFIGURATION_LABELS, ProtocolSettings, rows_to_csv, run_protocol
from services.decode_service import decode_expertise
from services.demo_service import synthetic_chest_phantom, synthetic_dicom_bytes
from services.dicom_io import DicomImage, IDENTITY_KEYWORDS, is_dicom, read_dicom, write_stego_dicom
from services.encode_service import encode_expertise, inspect_capacity
from services.evaluation_service import evaluate_embedding
from services.image_service import MedicalImage, image_metadata, load_image_bytes, png_bytes
from web import imaging
from web.schemas import DecodeRequest, EncodeRequest, EvaluateRequest, FilePayload, InspectRequest

# A 4096 x 4096 16-bit DICOM is 32 MiB; base64 adds a third.
MAX_FILE_BYTES = 40 * 1024 * 1024
MAX_REQUEST_BYTES = 120 * 1024 * 1024
HEAVY_CONCURRENCY = 2
HEAVY_WAIT_SECONDS = 60.0
FRONTEND_DIST = Path(__file__).resolve().parent / "frontend" / "dist"

_AUTH_MESSAGE = (
    "Autentikasi gagal: password salah, atau citra/payload telah berubah. Tidak ada data yang dipulihkan."
)
_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; connect-src 'self'; font-src 'self'; "
    "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
)


class ApiError(Exception):
    """An expected failure with a stable machine code and a safe message."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": code, "message": message}},
        status_code=status,
        headers={"Cache-Control": "no-store"},
    )


def _domain_error(error: MedCryptError | ValueError) -> ApiError:
    """Map a core/service exception to an API error without leaking detail."""

    if isinstance(error, AuthenticationError):
        return ApiError(400, "authentication_failed", _AUTH_MESSAGE)
    if isinstance(error, UnsupportedPayloadError):
        return ApiError(400, "not_medcrypt", str(error))
    if isinstance(error, CorruptedPayloadError):
        return ApiError(400, "malformed_document", str(error))
    if isinstance(error, InsufficientCapacityError):
        return ApiError(400, "insufficient_capacity", str(error))
    if isinstance(error, MaskApprovalRequiredError):
        return ApiError(400, "mask_not_approved", str(error))
    if isinstance(error, ImageValidationError):
        return ApiError(400, "invalid_image", str(error))
    if isinstance(error, DependencyUnavailableError):
        return ApiError(503, "dependency_unavailable", str(error))
    return ApiError(400, "invalid_input", str(error))


class _BodyLimit:
    """ASGI middleware that rejects bodies above ``limit`` bytes, chunked included."""

    def __init__(self, app: Any, limit: int) -> None:
        self.app, self.limit = app, limit

    async def __call__(self, scope: dict[str, Any], receive: Callable, send: Callable) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        declared = dict(scope.get("headers") or []).get(b"content-length")
        if declared is not None and (not declared.isdigit() or int(declared) > self.limit):
            await _error(413, "request_too_large", "Berkas atau permintaan terlalu besar.")(scope, receive, send)
            return
        received = 0

        async def limited_receive() -> dict[str, Any]:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.limit:
                    raise ApiError(413, "request_too_large", "Berkas atau permintaan terlalu besar.")
            return message

        await self.app(scope, limited_receive, send)


class _Gate:
    """Bound the number of simultaneous KDF/encode/evaluation operations."""

    def __init__(self, slots: int, wait_seconds: float) -> None:
        self._semaphore = threading.BoundedSemaphore(slots)
        self._wait = wait_seconds

    @contextmanager
    def slot(self) -> Iterator[None]:
        if not self._semaphore.acquire(timeout=self._wait):
            raise ApiError(503, "busy", "Server sedang memproses permintaan lain. Coba lagi sebentar.")
        try:
            yield
        finally:
            self._semaphore.release()


def _decode_file(payload: FilePayload) -> bytes:
    if len(payload.data_b64) > (MAX_FILE_BYTES * 4) // 3 + 8:
        raise ApiError(413, "file_too_large", "Berkas melebihi batas 40 MB.")
    try:
        data = base64.b64decode(payload.data_b64, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ApiError(400, "invalid_file", "Isi berkas tidak dapat dibaca.") from exc
    if not data:
        raise ApiError(400, "invalid_file", "Berkas kosong.")
    return data


def _load(payload: FilePayload, *, stego: bool = False) -> tuple[MedicalImage, DicomImage | None]:
    data = _decode_file(payload)
    if is_dicom(data):
        dicom = read_dicom(data)
        return dicom.image, dicom
    return load_image_bytes(data, require_png=stego), None


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _image_info(image: MedicalImage, dicom: DicomImage | None) -> dict[str, Any]:
    info: dict[str, Any] = dict(image_metadata(image))
    info["converted_to_grayscale"] = image.converted_to_grayscale
    info["is_dicom"] = dicom is not None
    return info


def _mask_info(mask: Any) -> dict[str, Any]:
    return {
        "roi_coverage_percent": mask.roi_coverage_percent,
        "roni_percent": mask.roni_percent,
        "roni_pixels": mask.roni_pixel_count,
        "marker_pixels": int(mask.marker.sum()),
        "body_threshold": mask.body_threshold,
        "background_threshold": mask.background_threshold,
        "margin_px": mask.margin_px,
    }


def _finite(value: Any) -> Any:
    """JSON has no Infinity/NaN; send them as null with the meaning in the field name."""

    if isinstance(value, float) and (value != value or value in (float("inf"), float("-inf"))):
        return None
    if isinstance(value, dict):
        return {key: _finite(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_finite(item) for item in value]
    if hasattr(value, "item") and callable(value.item):  # numpy scalar
        return _finite(value.item())
    return value


def create_app(*, serve_frontend: bool = True) -> Any:
    """Build the ASGI application (FastAPI wrapped in the body-size limiter)."""

    app = FastAPI(
        title="MedCrypt v2 API",
        version=str(PROTOCOL_VERSION),
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )
    gate = _Gate(HEAVY_CONCURRENCY, HEAVY_WAIT_SECONDS)

    @app.exception_handler(ApiError)
    async def _api_error(_: Request, error: ApiError) -> JSONResponse:
        return _error(error.status, error.code, error.message)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(_: Request, error: RequestValidationError) -> JSONResponse:
        # FastAPI's default body echoes the submitted input, password included.
        fields = sorted({".".join(str(part) for part in item.get("loc", ())[1:]) for item in error.errors()})
        return _error(422, "invalid_request", "Permintaan tidak valid pada field: " + ", ".join(fields))

    @app.exception_handler(Exception)
    async def _unexpected(_: Request, __: Exception) -> JSONResponse:
        return _error(500, "internal_error", "MedCrypt tidak dapat menyelesaikan operasi ini dengan aman.")

    @app.middleware("http")
    async def _headers(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        try:
            response = await call_next(request)
        except ApiError as error:  # raised by the body limiter while reading
            response = _error(error.status, error.code, error.message)
        response.headers["Content-Security-Policy"] = _CSP
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @contextmanager
    def domain() -> Iterator[None]:
        try:
            yield
        except (MedCryptError, ValueError) as error:
            raise _domain_error(error) from None

    @app.get("/api/meta")
    def meta() -> dict[str, Any]:
        return {
            "protocol_version": PROTOCOL_VERSION,
            "header_bytes": HEADER_BYTES,
            "header_bits": HEADER_BITS,
            "min_password_chars": MIN_PASSWORD_CHARS,
            "max_file_bytes": MAX_FILE_BYTES,
            "max_image_pixels": MAX_IMAGE_PIXELS,
            "kdf_profile": PROFILE_STANDARD.name,
            "choices": {
                "modality": list(MODALITIES),
                "projection": list(PROJECTIONS),
                "position": list(POSITIONS),
                "sex": list(SEXES),
            },
            "configurations": CONFIGURATION_LABELS,
            "identity_tags": list(IDENTITY_KEYWORDS),
        }

    @app.get("/api/samples/{kind}")
    def sample(kind: str, seed: int = 0) -> Response:
        """A synthetic phantom to try the workflow without any real image."""

        if not 0 <= seed <= 9_999:
            raise ApiError(400, "invalid_input", "Seed harus 0–9999.")
        if kind == "png":
            data = png_bytes(MedicalImage(synthetic_chest_phantom(512, seed=seed).pixels))
            return Response(data, media_type="image/png")
        if kind == "dicom":
            return Response(synthetic_dicom_bytes(512, seed=seed), media_type="application/dicom")
        raise ApiError(404, "not_found", "Jenis sampel tidak dikenal.")

    @app.post("/api/inspect")
    def inspect(request: InspectRequest) -> dict[str, Any]:
        with domain():
            image, dicom = _load(request.file)
            preview = inspect_capacity(image)
        return _finite(
            {
                "image": _image_info(image, dicom),
                "mask": _mask_info(preview.mask),
                "capacity_bytes": preview.body_capacity_bytes,
                "max_plaintext_bytes": preview.max_plaintext_bytes,
                "preview_png": imaging.preview(image),
                "overlay_png": imaging.overlay(image, preview.mask),
                "form_defaults": defaults_from_dicom(dicom.identity, dicom.acquisition) if dicom else {},
                "identity_tags_found": sorted(dicom.identity) if dicom else [],
            }
        )

    @app.post("/api/encode")
    def encode(request: EncodeRequest) -> dict[str, Any]:
        with domain(), gate.slot():
            image, dicom = _load(request.file)
            result = encode_expertise(
                image,
                request.expertise,
                request.password,
                mask_approved=request.mask_approved,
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
                stego_bytes = write_stego_dicom(dicom, result.stego, deidentify=True)
                file_name, mime = "medcrypt_stego.dcm", "application/dicom"
            else:
                stego_bytes = png_bytes(result.stego)
                file_name, mime = "medcrypt_stego.png", "image/png"
        metrics["cover_file_bytes"] = image.source_size_bytes
        metrics["stego_file_bytes"] = len(stego_bytes)
        metrics["document_bytes"] = result.document_bytes
        return _finite(
            {
                "file": {"name": file_name, "mime": mime, "data_b64": _b64(stego_bytes)},
                "deidentified": dicom is not None,
                "identity_tags_moved": sorted(dicom.identity) if dicom else [],
                "metrics": metrics,
                "mask": _mask_info(result.mask),
                "images": {
                    "original_png": imaging.preview(image),
                    "stego_png": imaging.preview(result.stego),
                    "difference_png": imaging.difference(image, result.stego),
                    "overlay_png": imaging.overlay(image, result.mask),
                },
            }
        )

    @app.post("/api/decode")
    def decode(request: DecodeRequest) -> dict[str, Any]:
        with domain(), gate.slot():
            image, _ = _load(request.file, stego=True)
            result = decode_expertise(image, request.password)
        return _finite(
            {
                "expertise": result.expertise,
                "dicom_identity": result.dicom_identity,
                "created_at": result.created_at,
                "body_bytes": result.body_bytes,
                "kdf_seconds": result.kdf_seconds,
                "processing_seconds": result.processing_seconds,
                "mask": _mask_info(result.mask),
            }
        )

    @app.post("/api/evaluate")
    def evaluate(request: EvaluateRequest) -> dict[str, Any]:
        with domain(), gate.slot():
            if request.source == "synthetic":
                items: list[DatasetItem] = list(synthetic_dataset(request.count, size=request.size, seed=request.seed))
                description = f"synthetic phantoms n={request.count} size={request.size} (bukan citra pasien)"
            else:
                if len(request.files) < 2:
                    raise ApiError(400, "invalid_input", "Evaluasi membutuhkan minimal dua citra.")
                items = []
                for payload in request.files:
                    image, _ = _load(payload)
                    items.append(DatasetItem(image_id=payload.name, image=image, group="uploaded"))
                description = f"uploaded images n={len(items)}"
            result = run_protocol(
                items,
                ProtocolSettings(seed=request.seed, include_max_payload=request.include_max),
                dataset_description=description,
            )
        return _finite(
            {
                "acceptance": result.acceptance,
                "summary": result.summary_rows,
                "tamper": result.tamper_rows,
                "manifest": result.manifest,
                "csv": {
                    "results": rows_to_csv(result.rows),
                    "summary": rows_to_csv(result.summary_rows),
                    "tamper": rows_to_csv(result.tamper_rows),
                    "manifest": json.dumps(_finite(result.manifest), indent=2, ensure_ascii=False),
                },
            }
        )

    @app.get("/api/{path:path}")
    def unknown_api(path: str) -> JSONResponse:
        return _error(404, "not_found", "Endpoint tidak ditemukan.")

    if serve_frontend and FRONTEND_DIST.is_dir():
        app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")
    else:

        @app.get("/")
        def no_frontend() -> JSONResponse:
            return JSONResponse(
                {"message": "Frontend belum di-build. Jalankan: cd web/frontend && npm install && npm run build"}
            )

    return _BodyLimit(app, MAX_REQUEST_BYTES)

