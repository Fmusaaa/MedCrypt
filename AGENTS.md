# MedCrypt Development Contract

## Project identity

**MedCrypt v2** is an academic prototype that encrypts a radiology expertise record with AES-256-GCM and embeds it in a chest radiograph **only in the air outside the body** (an anatomical RONI), so every diagnostic pixel stays bit-identical. It is not a clinical system, a PACS/SATUSEHAT integration, or a certified diagnostic tool. The requirements source is `PRD MedCrypt v2.md`.

## Objectives

- Encrypt a structured radiology expertise record (zlib-compressed JSON) with authenticated encryption.
- Embed it with LSB-1 only in an anatomically derived RONI: body silhouette, lungs, mediastinum, pleura and thoracic bones are never modified.
- Bind the encrypted payload to its image so that a wrong password, any pixel change, or a transplanted payload makes decryption fail.
- Support 8-bit PNG/BMP/TIFF and 8/16-bit DICOM, including header de-identification.
- Measure image quality, capacity, steganalysis, tamper detection and timing from real runs only, through a reproducible evaluation protocol (configurations A–D, RQ1–RQ5).

## Approved stack

- Python 3.11+ (tested with the project `.venv`; exact versions in `requirements.lock`).
- Web app: FastAPI + uvicorn JSON API (`web/`) with a React + TypeScript + Vite + Tailwind frontend (`web/frontend/`), served locally on 127.0.0.1. Streamlit (`app.py`) remains as an alternative UI.
- NumPy, SciPy (`ndimage` labelling/filling/dilation) and Pillow for image handling.
- `pydicom` for DICOM read/write.
- `cryptography` (AES-GCM, HKDF) and `argon2-cffi` (Argon2id).
- scikit-image (SSIM), SciPy stats (chi-square, AUC), Matplotlib (figures), pytest.
- Optional, evaluation only: `torchxrayvision` for RQ5. The application never imports it.

## Fixed algorithms and protocol rules (protocol v2)

1. **Encryption:** AES-256-GCM, fresh random 96-bit nonce per payload, 128-bit tag. Never an unauthenticated cipher.
2. **Password KDF:** Argon2id with a fresh 16-byte salt. Profiles are fixed and selected by two header bits: standard (64 MiB, t=3, p=1, the app default), OWASP minimum (19 MiB, t=2, p=1) and PBKDF2-HMAC-SHA256 600k as a compatibility option only. New passwords must have at least 12 characters.
3. **Key separation:** HKDF-SHA256 with labels `medcrypt/v2/aead` and `medcrypt/v2/perm`. The AEAD key never drives the permutation.
4. **Steganography:** LSB-1 only, one bit per pixel of one grayscale channel, MSB-first per byte. For 16-bit data only bit 0 inside Bits Stored. Output is lossless PNG or uncompressed DICOM; never JPEG, resizing or higher-bit embedding.
5. **Positions:** the 38-byte public header uses the first 304 RONI pixels in raster order; the body uses a partial Fisher–Yates shuffle of the remaining RONI pixels driven by the HMAC-SHA256 counter CSPRNG keyed with the permutation key. Never Python's `random` (or `numpy.random`) for security-relevant work.
6. **Masking:** the anatomical mask is computed only from pixels with bit 0 cleared, so sender and receiver derive the same mask. It is a candidate, never proof of clinical safety; encoding requires an explicit inspection/approval action. Mask modes `WHOLE_IMAGE` and `DARK_THRESHOLD` exist only as experimental baselines.
7. **Integrity:** the AES-GCM AAD is a SHA-256 image fingerprint over shape, depth, polarity, mask version, the public header, and every pixel bit except the LSBs of the exact embedding positions. Decryption therefore authenticates both the payload and the carrier image. Failure messages must not reveal which check failed.

Any change to these rules requires a new ADR in `docs/DECISION_LOG.md`, a protocol/mask version bump where serialized behaviour changes, and matching tests.

## Architecture conventions

- `core/` holds pure, independently testable primitives: `key_derivation`, `encryption`, `payload`, `hashing`, `roi`, `permutation`, `steganography`.
- `services/` orchestrates workflows (`encode_service`, `decode_service`, `image_service`, `dicom_io`, `evaluation_service`, `demo_service`) and turns low-level failures into safe domain errors.
- `evaluation/` computes metrics, steganalysis and the batch protocol only from actual images and timings.
- `components/` contains presentation helpers only; no cryptographic or persistence logic.
- `web/api.py` is a stateless transport layer over `services/`: files travel as base64 JSON (no multipart spooling to disk), request bodies are capped, KDF-heavy work is bounded by a semaphore, validation errors never echo submitted values, and all state lives in the browser tab's memory. `web/frontend/` holds presentation only; no cryptography runs in the browser.
- `app.py` is a thin Streamlit composition layer. Session state is transient and never holds passwords, plaintext or keys; "Hapus sesi lokal" clears it.
- Images are decoded in memory. The evaluation CLI writes only measurement CSV/JSON and figures, never images, payloads or patient data.

## Coding and security standards

- Type hints, docstrings, and explicit domain exceptions on public functions.
- Validate image layout, depth, Bits Stored, size, capacity, KDF profile, header fields, decompressed size and every expertise field before processing or allocating.
- Never log patient data, passwords, keys, plaintext or payload bytes.
- Reject invalid AES-GCM tags with one fixed message and never surface partial plaintext.
- Only real or synthetic de-identified data: public datasets (e.g. NIH ChestX-ray14) and the built-in phantoms.

## Testing requirements

- Unit tests for KDF/encryption, header parsing, Otsu/mask stability, permutation, LSB round-trips (8/16-bit), fingerprint, capacity boundaries, DICOM I/O, metrics, steganalysis, the protocol, the web API (`tests/test_web_api.py`) and the Streamlit UI. The frontend must pass `npm run build` (TypeScript strict).
- Negative tests for wrong passwords, malformed headers, corrupted bodies, ROI/RONI pixel changes, transplanted payloads, JPEG/resize/crop/noise, insufficient capacity, JPEG input and invalid expertise fields.
- Never claim a test passed until it has run; record commands and outcomes in `docs/TEST_REPORT.md`.

## Documentation discipline

Before a material change, read this file, `docs/DEVELOPMENT_LOG.md` and `docs/DECISION_LOG.md`. Keep these synchronized with the implementation:

- `docs/SYSTEM_ARCHITECTURE.md` (structure and data flows)
- `docs/ALGORITHM_SPECIFICATION.md` (protocol and algorithms)
- `docs/EVALUATION_PROTOCOL.md` (experiment design and measured results)
- `docs/DECISION_LOG.md`, `docs/DEVELOPMENT_LOG.md`, `docs/TEST_REPORT.md`, `docs/SECURITY_MODEL.md`
