# MedCrypt Development Log

## 2026-11-11 — v2 implementation from `PRD MedCrypt v2.md`

**Current phase:** PRD phases 1–3 complete; phase 4 (NIH experiments, manuscript) pending the dataset.

### Completed

- Archived the v1 source in `backup/medcrypt-v1-baseline.tar.gz` (git-ignored).
- **Protocol v2** (`MDC2`): 38-byte public header (magic, version, flags, salt, nonce, length), fixed KDF profiles, HKDF labels `medcrypt/v2/aead` / `medcrypt/v2/perm`, image fingerprint as AES-GCM AAD, password-confirmation tag removed, one fixed authentication-failure message (ADR-007–009).
- **Anatomical RONI** (`core/roi.py`): exact-integer Otsu, largest component, hole filling, row/column span closure, 2 % dilation, marker exclusion, second Otsu for air (ADR-010). Baseline masks for configurations A–C.
- **Image model:** one grayscale channel; PNG/BMP/TIFF input with colour → gray; 16-bit PNG; JPEG/WebP/GIF rejected.
- **DICOM** (`services/dicom_io.py`): Bits Stored, MONOCHROME1, de-identification of identity tags into the encrypted payload, uncompressed output with a new SOP Instance UID; rejection of pydicom's silent masking of out-of-range bits.
- **Expertise record** (F2): identity, RM number, accession, modality, projection, position, kV, mAs, clinical, description, impression, ICD-10; zlib before encryption.
- **Evaluation** (F9): chi-square (full and raster prefix), RS (rate and asymmetry), AUC, tamper suite (RQ4), RQ5 hook for torchxrayvision, NIH ChestX-ray14 sampler, protocol A–D, CSV/JSON/figures, CLI `python -m evaluation.run_protocol`.
- **UI:** Indonesian Streamlit pages with disclaimer everywhere, expertise form, mask overlay, difference map, PSNR/SSIM/ROI MSE/coverage/capacity, steganalysis table, batch Evaluation page with CSV export, synthetic chest and DICOM phantoms.
- `requirements.txt` updated (scipy, pydicom), `requirements.lock` pinned, `.gitignore` added, `AGENTS.md` and all docs rewritten for v2.

### Tests executed

`.venv/bin/python -m pytest -q` → **113 passed** (see `docs/TEST_REPORT.md`). Synthetic protocol run: 20 phantoms at 1024², RQ1/RQ2/RQ4 pass, RQ3 partly fails (RS), RQ5 not run (`docs/EVALUATION_PROTOCOL.md`).

### Known issues and limitations

- All measured results so far are on synthetic phantoms; they are not journal evidence.
- RQ3: keyed positions defeat the prefix chi-square attack, but RS detects the embedding rate equally for A and D.
- Span closure may over-protect concave regions, lowering capacity (safe direction).
- De-identification is not a full PS3.15 profile.

### Next action

Obtain NIH ChestX-ray14 into `data/nih/`, run the protocol (200 PA images) with `--rq5`, review mask overlays, and record the results in `docs/EVALUATION_PROTOCOL.md`.

---

## 2026-11-11 — v1 project initialization (history)

Built the v1 prototype: AES-256-GCM, Argon2id/PBKDF2, HKDF, CRC-checked bootstrap header with password confirmation, LSB-normalized Otsu candidate RONI on L/RGB/RGBA, HMAC-CSPRNG Fisher–Yates, separate carrier fingerprint, Streamlit UI, 23 passing tests. Superseded by v2 (ADR-007).
