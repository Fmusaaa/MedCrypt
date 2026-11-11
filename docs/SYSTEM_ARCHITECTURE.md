# MedCrypt System Architecture

**Status:** v2 implementation architecture  
**Date:** 2026-11-11

## Scope and design goals

MedCrypt v2 is a local, session-only Streamlit prototype with a reproducible evaluation CLI. It encrypts a radiology expertise record with AES-256-GCM and embeds it with keyed LSB-1 only in the air outside the body of a chest radiograph. The diagnostic region stays bit-identical, and the payload is cryptographically bound to its image. It makes no clinical claim and no robustness claim against lossy or geometric transformation.

## Component model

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
