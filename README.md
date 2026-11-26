# MedCrypt v2

Anatomy-aware encrypt-then-embed steganography for chest radiographs: a radiology expertise record is encrypted with **AES-256-GCM** and hidden with **LSB-1** only in the **air outside the body**. Lungs, mediastinum, pleura and thoracic bones stay bit-identical, and any change to the image makes decryption fail.

> Academic prototype for the Kriptografi course (UDINUS) and a journal manuscript. **Not a clinical system.** Use only public de-identified datasets or the built-in synthetic phantoms.

## What it does

- **Encryption:** Argon2id (salt 16 B, 64 MiB, t=3) → HKDF-SHA256 (`medcrypt/v2/aead`, `medcrypt/v2/perm`) → AES-256-GCM (nonce 12 B, tag 16 B) over zlib-compressed JSON.
- **Anatomical RONI:** Otsu on bit-0-cleared pixels → body silhouette → fill holes (lungs) → span closure → 2 % dilation → markers excluded → RONI = outside air only. Identical mask before and after embedding.
- **Image binding:** the AES-GCM AAD is a SHA-256 fingerprint of the whole image (except the embedding LSBs) and the public header, so ROI edits and payload transplants are rejected.
- **Embedding:** 38-byte public header in the first 304 RONI pixels; body at keyed Fisher–Yates positions (HMAC-SHA256 CSPRNG).
- **Formats:** PNG/BMP/TIFF (colour converted to gray), 16-bit PNG, DICOM 8/16-bit with header de-identification. JPEG is rejected.
- **Evaluation:** PSNR, SSIM, ROI MSE, ROI coverage, capacity, chi-square and RS steganalysis, tamper and fragility tests, configurations A–D, CSV and figures.

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.lock
```

**Web app (recommended).** Build the frontend once (Node.js 20+), then start the local server and open http://127.0.0.1:8000:

```bash
cd web/frontend && npm ci && npm run build && cd ../..
python -m web
```

During frontend development, run `python -m web` and `npm run dev` (in `web/frontend`) together; Vite proxies `/api` to port 8000.

**Streamlit (alternative UI):**

```bash
streamlit run app.py
```

Tests:

```bash
python -m pytest -q
```

Evaluation protocol (phantoms, then NIH ChestX-ray14 — see `docs/EVALUATION_PROTOCOL.md`):

```bash
python -m evaluation.run_protocol --synthetic 20 --size 1024 --out results/synthetic_phantoms
```

## Using the app

The web app has the pages Beranda, Encode, Decode, Evaluasi and Metode; the Streamlit app offers the same workflow:

1. **Encode:** choose the synthetic chest phantom, the synthetic DICOM phantom, or upload a lossless image/DICOM. Check the mask overlay (green ROI, blue RONI, orange markers), fill in the expertise form, set a password of at least 12 characters, approve the mask, and download the stego PNG/DICOM.
2. **Decode:** upload the unchanged stego PNG/DICOM and enter the password.
3. **Analisis citra:** original, stego, difference map, overlay, and all measured metrics.
4. **Evaluasi:** run configurations A–D on phantoms or uploaded images and export CSV.

## Documentation

- [Development contract](AGENTS.md) · [PRD](PRD%20MedCrypt%20v2.md)
- [Architecture and web API](docs/SYSTEM_ARCHITECTURE.md) · [Algorithm specification](docs/ALGORITHM_SPECIFICATION.md)
- [Evaluation protocol and results](docs/EVALUATION_PROTOCOL.md) · [Test report](docs/TEST_REPORT.md)
- [Decision log](docs/DECISION_LOG.md) · [Security model](docs/SECURITY_MODEL.md) · [Roadmap](docs/DEVELOPMENT_ROADMAP.md) · [Development log](docs/DEVELOPMENT_LOG.md)

## Limitations

LSB is fragile: JPEG, resize, crop or noise destroys the payload (always detected, never wrong data). The anatomical mask is a computed candidate that must be reviewed. RS steganalysis can estimate the embedding rate. De-identification covers direct identifier tags only.
