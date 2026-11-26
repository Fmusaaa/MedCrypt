# MedCrypt System Architecture

**Status:** v2 implementation architecture  
**Date:** 2026-11-11

## Scope and design goals

MedCrypt v2 is a local, session-only Streamlit prototype with a reproducible evaluation CLI. It encrypts a radiology expertise record with AES-256-GCM and embeds it with keyed LSB-1 only in the air outside the body of a chest radiograph. The diagnostic region stays bit-identical, and the payload is cryptographically bound to its image. It makes no clinical claim and no robustness claim against lossy or geometric transformation.

## Component model

Two user interfaces share one engine:

```text
Browser (React SPA, web/frontend)          Streamlit (app.py)
        │  JSON over HTTP, 127.0.0.1                │  in-process
        ▼                                           │
web/api.py (FastAPI, stateless)                     │
  /api/meta · /api/samples/{png,dicom}              │
  /api/inspect · /api/encode · /api/decode          │
  /api/evaluate                                     │
        └──────────────────┬────────────────────────┘
                           ▼
                      services/ → core/ , evaluation/
```

```text
app.py (Streamlit: Dashboard · Encode · Decode · Analisis citra · Evaluasi)
  ├── components/      sidebar + disclaimer, expertise form, image/mask overlay, comparison panels
  └── services/
        ├── encode_service      validate → mask → keys → header → positions → AAD → AES-GCM → LSB-1
        ├── decode_service      mask → header → keys → positions → AAD → AES-GCM → schema
        ├── image_service       in-memory PNG/BMP/TIFF load, grayscale conversion, PNG output
        ├── dicom_io            pydicom read, Bits Stored, de-identification, uncompressed write
        ├── evaluation_service  measured per-encode metrics for the UI
        └── demo_service        seeded synthetic chest phantoms (8-bit, 16-bit, DICOM)
              │
              ├── core/key_derivation   Argon2id profiles, PBKDF2 compatibility, HKDF labels
              ├── core/encryption       AES-256-GCM (nonce supplied from the header)
              ├── core/payload          38-byte public header, expertise schema, zlib document
              ├── core/hashing          image fingerprint used as AAD
              ├── core/roi              exact Otsu, anatomical mask, baseline masks
              ├── core/permutation      HMAC-SHA256 CSPRNG + partial Fisher–Yates
              └── core/steganography    LSB-1 read/write for uint8/uint16, capacity
evaluation/
  metrics · steganalysis (chi-square, RS, AUC) · tamper (RQ4) · diagnostic_fidelity (RQ5)
  dataset (phantoms, folders, NIH ChestX-ray14 sampling) · protocol (A–D) · plots · run_protocol (CLI)
```

The PRD lists `crypto.py`, `roi.py`, `stego.py`, `dicom_io.py`, `metrics.py`. They map to `core/encryption.py` + `core/key_derivation.py`, `core/roi.py`, `core/steganography.py` + `core/permutation.py`, `services/dicom_io.py` and `evaluation/metrics.py`.

## Web application (ADR-013)

`python -m web` starts uvicorn on 127.0.0.1:8000 and serves the API plus the built React app (`web/frontend/dist`). The React pages are Beranda, Encode (choose image → review mask → expertise form → result), Decode, Evaluasi, and Metode. The frontend only presents; every mask, key, cipher and metric is computed by the Python services.

| Endpoint | Purpose |
| --- | --- |
| `GET /api/meta` | Protocol constants and form choices |
| `GET /api/samples/{png,dicom}?seed=` | Synthetic phantom (8-bit PNG or 12-bit DICOM) |
| `POST /api/inspect` | Image info, mask statistics, capacity, preview and overlay PNGs, DICOM form defaults |
| `POST /api/encode` | Stego file (base64), measured metrics, original/stego/difference/overlay previews |
| `POST /api/decode` | Expertise, original DICOM identity, timings |
| `POST /api/evaluate` | Protocol A–D on phantoms or uploaded files; acceptance, summary, tamper rows, CSV/JSON |

Transport rules: files are base64 inside JSON (no multipart temp files); bodies over 120 MB are rejected before reading; at most two KDF-heavy operations run at once; validation errors list field names only; every authentication failure returns HTTP 400 `authentication_failed` with the fixed message; responses carry `Cache-Control: no-store` and a strict CSP. Display previews are reduced to at most 1024 px per side, and the difference map uses block-max reduction so a single changed pixel stays visible.

## Security boundary

The UI is not a trusted clinical environment. Passwords, plaintext, keys and images exist only in the running Streamlit session. Session state keeps the last cover/stego images, the mask and the metrics so the Analysis page can show them; it never keeps the password or the expertise plaintext. "Hapus sesi lokal" clears all of it. Core and service modules write no files and no logs. The evaluation CLI writes measurement CSV/JSON and figures only.

## Encode flow

```text
Cover (PNG/BMP/TIFF/DICOM)          Expertise form (F2)            Password (≥ 12 chars)
  → 1-channel gray, Bits Stored        → validate fields                → fresh salt16
  → anatomical mask (bit 0 cleared)    → canonical JSON + DICOM identity  → Argon2id → HKDF
  → overlay + operator approval        → zlib                            → k_aead, k_perm
              └────────────── capacity check: (RONI − 304)/8 ≥ len + 16 ──────────────┘
  → header38 (MDC2, flags, salt, nonce, length) → C[0:304] in raster order
  → Fisher–Yates(k_perm) over C[304:] → body positions
  → AAD = SHA-256(image with exactly those LSBs cleared + header + shape/depth)
  → body = AES-256-GCM(k_aead, nonce, document, AAD)
  → LSB-1 write → PNG, or DICOM with identity tags blanked and a new SOP Instance UID
```

## Decode flow

```text
Stego PNG/DICOM + password
  → recompute mask (identical: bit 0 never affects it)
  → read header38 from C[0:304]; check magic/version/flags against the image
      └─ unreadable → "tidak ditemukan payload MedCrypt v2"
  → derive keys → rebuild body positions → recompute AAD → AES-GCM decrypt
      └─ any failure → one fixed message: wrong password or changed image/payload
  → bounded zlib decompress → strict schema → show expertise and original DICOM identity
```

## Error model

| Condition | User-facing category | Plaintext exposed? |
| --- | --- | --- |
| No MDC2 header, mismatched flags, unknown KDF profile | "Tidak ditemukan payload MedCrypt v2" | No |
| Wrong password, any pixel or header change, transplanted payload, impossible length | "Autentikasi gagal: password salah, atau citra/payload telah berubah" | No |
| Authentic payload that is not a valid expertise document | Malformed document | No |
| Capacity too small | Required vs available bytes, with the narrow-collimation hint | n/a |

v1 had a separate password-confirmation tag and an "image integrity warning" that still released data. v2 removes both: the PRD requires that failure messages do not reveal the cause, and the image is now part of the AAD (ADR-008).

## Operational limits

- Fragile by design: JPEG, resize, crop, noise or editing makes decoding fail. This is always detected; wrong data is never returned.
- The anatomical mask is a computed candidate. Narrow collimation, obesity, over/under-exposure or burned-in text can make the RONI too small or wrong; the overlay review is mandatory.
- De-identification covers direct identifier tags only, not a full DICOM PS3.15 profile.
