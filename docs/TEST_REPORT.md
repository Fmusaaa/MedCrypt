# MedCrypt Test Report

**Status:** Executed for protocol v2.  
**Last updated:** 2026-11-27

## Environment

- Python 3.14.0 in the project `.venv`, Apple M4 (arm64). Exact library versions: `requirements.lock` (pydicom 3.0.2, cryptography 50.0.2, argon2-cffi 25.1.0, numpy 2.5.4, scipy 1.18.1, streamlit 1.67.0).
- Most tests use the Argon2id OWASP-minimum profile (19 MiB, t=2, p=1). `test_standard_kdf_profile_round_trip` and the UI tests use the application default (64 MiB, t=3, p=1).

## Automated test result

```text
$ .venv/bin/python -m pytest -q -W ignore::DeprecationWarning
........................................................................ [ 58%]
....................................................                     [100%]
124 passed in 13.93s
```

Streamlit's `AppTest` emits its usual bare-mode `ScriptRunContext` warnings; no application exception was reported.

## Coverage

| File | Tests | What is exercised |
| --- | --- | --- |
| `test_encryption.py` | 6 | AES-GCM round trip, fresh nonce, rejection of wrong AAD/tag/nonce/key and short bodies; HKDF v2 label separation; KDF profiles ≥ OWASP minimum and bounded; PBKDF2 compatibility; 12-character password rule |
| `test_payload.py` | 31 | 38-byte header layout, all flag combinations, rejection of bad magic/version/reserved bit/mask mode/KDF id/length; expertise validation (normalization and 16 invalid cases incl. projection, ICD-10, kV/mAs, date); zlib document round trip; malformed and trailing-data documents; zlib-bomb bound |
| `test_roi.py` | 10 | exact Otsu vectors; bit-0 independence for 8/16 bit; lungs, nodule and marker protection; mask identical after random LSBs for all mask modes; lateral lung leak; naive mask lands on lungs; image with no body has no RONI; MONOCHROME1 equivalence; 8 vs 16-bit agreement |
| `test_steganography.py` | 7 | LSB-1 round trip on uint8 and uint16 (upper bits untouched, ±1 max); MSB-first order; capacity formula `(RONI−304)//8`; invalid positions; fingerprint ignores only embedding LSBs and binds header, depth, polarity, shape and position set |
| `test_permutation.py` | 3 | keyed Fisher–Yates determinism, uniqueness, key sensitivity, capacity error, equality with a full reference shuffle |
| `test_encode_decode.py` | 15 | round trip (array and PNG); ROI bit-identical and only RONI LSBs change; header readable in raster order; fresh salt/nonce per encode; identical message for wrong password and tampering; ROI, marker, unused-RONI, body, salt, nonce, length, magic and flags changes rejected; payload transplant and brightness shift rejected; JPEG/crop/rotate never return data; non-stego image; mask approval and password policy; exact capacity boundary; baselines A–C round trip and touch the ROI while D does not; 16-bit PNG; standard KDF |
| `test_image_service.py` | 8 | PNG/BMP/TIFF load; RGB/RGBA → gray (gray RGB unchanged); 16-bit PNG; lossless output; JPEG/WebP/GIF rejected; stego must be PNG; empty, unreadable, tiny, multi-frame rejected; layout/depth/range checks |
| `test_dicom_io.py` | 11 | Bits Stored = 12 read; identity and acquisition extraction; de-identified output (identity tags blank, `PatientIdentityRemoved`, no identity bytes in file, new SOP UID, Explicit VR LE); identity recovered from the payload; wrong password rejected; 16-bit ROI identical; implicit VR input; MONOCHROME1 embeds in bright air; 6 unsupported layouts; out-of-range pixels |
| `test_metrics.py` | 6 | PSNR/MSE/SSIM values; ROI-restricted metrics; RS estimate within ±0.06 of 25 %/50 % and monotonic asymmetry; chi-square detects full and sequential embedding; ROC AUC; RQ5 comparison |
| `test_protocol.py` | 6 | tamper suite rejects every attack; all configurations measured, D has ROI MSE 0, A at max touches the ROI; acceptance and manifest; outputs contain no images; CLI; folder loading and reproducible NIH sampling (PA only, one image per patient) |
| `test_demo_service.py` | 2 | phantom determinism, capacity, 16-bit phantom consistency |
| `test_web_api.py` | 11 | meta; inspect (mask, capacity formula, previews); encode→decode round trip with ROI unchanged; wrong password and ROI tamper give an identical 400 response with no data; cover image and JPEG rejected; approval, password and field validation; validation errors never echo the password; malformed base64 and oversized bodies (413); DICOM sample de-identified and identity recovered; security headers and unknown routes; evaluation endpoint |
| `test_app.py` | 8 | every page renders with the disclaimer; Encode form embeds a phantom with 0 ROI changes and keeps no password in session state; clearing the session; missing approval is refused; Evaluation page runs the protocol |

## Web frontend

- `cd web/frontend && npm run build` → `tsc -b` (strict) and `vite build` succeed.
- Manual browser check (built-in browser, `python -m web`): home page; Encode with the PNG phantom (mask review, form, result with 0 ROI pixels changed, PSNR 71.11 dB, difference map outside the body only); Decode of a synthetic DICOM stego (wrong password rejected with the generic message, correct password shows the report and the original DICOM identity); Evaluasi with 4 phantoms (acceptance cards, four charts, tamper table, CSV export buttons); Metode at 375 px width with no horizontal scroll. The only console error was the expected HTTP 400 from the wrong-password attempt.

The `DeprecationWarning` filter hides Starlette's notice that its TestClient prefers `httpx2`; it does not affect results.

## Executed experiments

- `python -m evaluation.run_protocol --synthetic 20 --size 1024 --seed 2026 --out results/synthetic_phantoms` — completed (first run 149 s; re-run 2026-11-11T17:06Z with the same pass/fail outcome); results in `docs/EVALUATION_PROTOCOL.md` §3.
- Timing check (5 × 1024² phantoms, standard KDF): encode 0.043 s, decode 0.042 s median, excluding KDF (0.088 s).

## Not yet validated

- NIH ChestX-ray14 run (200 PA images) — dataset not present.
- RQ5 diagnostic fidelity — `torchxrayvision` not installed.
- Real DICOM files from modalities (only synthetic DICOM objects were tested).
- Visual mask review of real radiographs and the optional blinded reader study.
