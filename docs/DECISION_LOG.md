# MedCrypt Decision Log

## ADR-001: Use a local modular Streamlit prototype

**Status:** Accepted  
**Date:** 2026-11-11

### Context

The project needs a demonstrable academic interface without a persistence, deployment, or multi-user authorization requirement.

### Decision

Use Streamlit as a thin local UI over separately testable Python core/services modules. Keep artifacts and sensitive values in session memory unless a user explicitly downloads a stego PNG.

### Consequences

- Faster demonstration and clear Python integration.
- No claim of production session isolation, clinical workflow, or durable audit storage.

## ADR-002: Use an authenticated public bootstrap header and keyed encrypted body

**Status:** Accepted  
**Date:** 2026-11-11

### Context

A decoder needs salt, KDF settings, and encrypted length before it can derive a key and reproduce keyed locations.

### Decision

Store a fixed public header in deterministic candidate-RONI scan order, then put `nonce || AES-GCM ciphertext || tag` into a password-keyed Fisher–Yates permutation of remaining candidate-RONI locations. Authenticate stable header fields as AES-GCM AAD.

### Consequences

- Header existence is visible and not confidential.
- Header tampering causes failed authentication or safe rejection.
- The encrypted body and patient information remain confidential under AES-256-GCM.

## ADR-003: Make LSB-normalized Otsu segmentation reproducible

**Status:** Accepted  
**Date:** 2026-11-11

### Context

Embedding changes LSBs, so segmentation directly over raw pixel values may produce a different mask during decode.

### Decision

Clear embeddable LSBs before both encode and decode segmentation, version the mask algorithm, and bind its SHA-256 digest into the header.

### Consequences

- A lossless, untransformed stego image reproduces the mask.
- Transformations can still invalidate the mask and payload, which is an explicit limitation.
- Otsu remains a candidate only and must be operator-reviewed.

## ADR-004: Separate payload authentication from carrier integrity reporting

**Status:** Accepted  
**Date:** 2026-11-11

### Context

An image hash covering modified LSBs becomes circular, while AES-GCM alone cannot describe carrier changes outside the encrypted bits.

### Decision

Store a carrier fingerprint that zeroes exactly the planned header/body LSB positions and validate it after successful decrypt. Keep AES-GCM as the authority for encrypted-payload authenticity.

### Consequences

- A carrier mismatch is reported as a warning after valid decryption.
- Selected LSB modifications are intentionally excluded; unused pixel changes remain detectable.

## ADR-005: Use a pure NumPy canonical segmentation implementation

**Status:** Accepted  
**Date:** 2026-11-11

### Context

An availability-dependent OpenCV/fallback path could produce a different RGB grayscale result across environments; its original fallback also risked 8-bit arithmetic overflow. A mask mismatch prevents decoding even for an otherwise intact lossless stego image.

### Decision

Define MedCrypt v1 segmentation as one dtype-safe, integer Rec. 601 grayscale operation followed by one pure-NumPy Otsu implementation. Remove the runtime OpenCV branch and retain a fixed test vector for the versioned mask behavior.

### Consequences

- Mask generation is reproducible independently of optional image-library availability.
- The approved Otsu algorithm remains unchanged; only its implementation is made canonical.
- The dependency surface is smaller, and any future segmentation change requires a new mask/protocol version.

## ADR-006: Bound desktop memory and untrusted KDF cost

**Status:** Accepted  
**Date:** 2026-11-11

### Context

Full candidate-position copies increase memory use at large image sizes, while a public header could otherwise request more Argon2 work than a normal encode.

### Decision

Use a sparse-equivalent partial Fisher–Yates swap map, cap images at 1.2 million pixels, and limit v1 decoder KDF settings to at most the 64 MiB/time-3/parallelism-1 Argon2id profile or the 600,000-iteration PBKDF2 compatibility profile.

### Consequences

- 1024×1024 radiographs remain in scope while transient desktop memory is bounded more conservatively.
- A decode click can still cost the normal Argon2 amount; this local prototype is not a network-facing password oracle.
- Future higher-cost settings need a new approved protocol/version decision.


---

# Protocol v2 decisions (PRD MedCrypt v2, 2026-11-11)

ADR-001 to ADR-006 remain the history of v1. ADR-002 (header layout and password confirmation), ADR-003 (RGB Otsu candidate RONI), ADR-004 (separate carrier fingerprint) and ADR-006 (v1 KDF bounds) are superseded by the decisions below. ADR-001 (Streamlit) and ADR-005 (canonical pure-NumPy segmentation) still apply in spirit: the v2 mask is canonical too.

## ADR-007: Replace protocol v1 with protocol v2 (no v1 compatibility)

**Status:** Accepted · **Date:** 2026-11-11

**Context.** The PRD keeps the v1 crypto foundation but changes the image model (one grayscale channel, 16-bit DICOM), the header (38 bytes) and the mask. The v1 gap analysis found that the Otsu candidate RONI covered about 99 % of the demo image, body included.

**Decision.** Introduce magic `MDC2`, protocol version 2 and mask version 2. Do not read v1 images. The v1 source is archived in `backup/medcrypt-v1-baseline.tar.gz`.

**Consequences.** Clean protocol without legacy branches. Images made with v1 must be re-encoded. Kept from v1: AES-256-GCM, Argon2id, HKDF, HMAC-CSPRNG Fisher–Yates, LSB-1, lossless output, in-memory sessions, mask approval.

## ADR-008: Bind the payload to the image through the AES-GCM AAD

**Status:** Accepted · **Date:** 2026-11-11

**Context.** v1 used a carrier fingerprint inside the plaintext, checked after decryption, so a changed image still released data with a warning. The PRD (RQ4) requires that ROI changes and payload transplantation are rejected, and that failure messages do not reveal the cause.

**Decision.** AAD = SHA-256 over shape, depth, polarity, mask version, the 38-byte header, and all pixel bits except the LSBs of the exact embedding positions. Remove the password-confirmation tag. All authentication failures produce one message.

**Consequences.** Any changed pixel, header bit or transplanted LSB plane makes decryption fail; no data is ever released from a modified image. The UI can no longer say "wrong password" specifically, which is intended. This replaces AGENTS.md v1 rule 7 ("mechanisms must not be conflated"); the contract was updated.

## ADR-009: Fixed KDF profiles in two header bits

**Status:** Accepted · **Date:** 2026-11-11

**Context.** The PRD header (38 B) has no room for free-form KDF parameters. The PRD asks for Argon2id with at least the OWASP minimum (19 MiB, t=2, p=1).

**Decision.** Three fixed profiles: standard 64 MiB/t=3/p=1 (default), OWASP minimum 19 MiB/t=2/p=1 (tests, batch experiments), PBKDF2-SHA256 600k (compatibility only). Encode passwords need at least 12 characters.

**Consequences.** An untrusted header can never request unbounded KDF work. The batch protocol uses the OWASP profile to keep 200-image runs practical; this is recorded in each run's manifest. Changing a profile needs a new profile id.

## ADR-010: Anatomical RONI from the body silhouette

**Status:** Accepted · **Date:** 2026-11-11

**Context.** On a chest radiograph the lungs are radiolucent (dark). A "dark area" RONI therefore embeds into the lung fields, where nodules are sought.

**Decision.** Mask version 2 per ALGORITHM_SPECIFICATION §2: exact-integer Otsu on bit-0-cleared pixels, largest component, hole filling, row/column span closure, 2 % dilation, bright detached components excluded as markers, and a second Otsu split so only direct-exposure air is RONI. The span closure is an addition beyond the PRD, made after a synthetic test with a leaking lateral chest wall showed that hole filling alone can let a lung escape.

**Consequences.** On the synthetic phantoms the ROI covers about 64 % and the RONI about 35 % of the image, 0 lesion pixels are touched, and the mask is identical before and after embedding. The capacity is lower than the naive masks (mean 46 KB vs 77 KB for C at 1024²). The span closure can over-protect concave regions (e.g. between the arm and the trunk), which only reduces capacity.

## ADR-011: Keep the HMAC-SHA256 CSPRNG instead of `numpy.random.Generator`

**Status:** Accepted · **Date:** 2026-11-11

**Context.** The PRD text suggests a Fisher–Yates driven by `numpy.random.Generator` seeded from k_perm. NumPy's PCG64 is not a cryptographic generator, and AGENTS.md forbids non-cryptographic randomness for security work.

**Decision.** Keep the v1 HMAC-SHA256 counter CSPRNG with rejection sampling (label bumped to `MedCrypt/fisher-yates/v2`). NumPy's generator is used only to draw phantoms, experiment payload bytes and tamper choices.

**Consequences.** Position secrecy rests on HMAC-SHA256 under a key derived from the password. Slightly slower than PCG64 (about 0.04 s for a 1 KB payload), well within the PRD time limit.

## ADR-012: Evaluation protocol design choices

**Status:** Accepted · **Date:** 2026-11-11

**Decision.** Four configurations A–D implemented through the same encode/decode code path using mask-mode and sequential flags in the header. Payloads in the protocol are random bytes (no patient data). Steganalysis uses chi-square (full and raster-prefix) and RS (rate and asymmetry); AUC by Mann–Whitney U with p-values rounded to 6 decimals. RQ5 uses torchxrayvision as an optional dependency. Only CSV/JSON and figures are written.

**Consequences.** Results are re-runnable from one command (`python -m evaluation.run_protocol`). Salt and nonce stay truly random per embedding, so bit positions differ between runs; the seed controls sampling, payload content and tamper choices.

## ADR-013: Web application with FastAPI and React alongside Streamlit

**Status:** Accepted · **Date:** 2026-11-27

**Context.** The Streamlit prototype is enough for a demo but limits the presentation (layout, multi-step flow, image comparison) wanted for the UAS demo and the journal's supplementary material.

**Decision.** Add `web/`: a FastAPI JSON API that calls the existing `services/` (the protocol stays in one Python implementation, covered by the same tests) and a React + TypeScript + Vite + Tailwind single-page app built to `web/frontend/dist` and served by the same process on 127.0.0.1 (`python -m web`). No cryptography is reimplemented in the browser. Transport choices that preserve the no-persistence rule:

- Files are sent as base64 inside JSON, because Starlette spools multipart uploads larger than 1 MB to a temporary file on disk.
- Requests are stateless; results and images live only in React state and are dropped by "Hapus sesi" or a reload. Nothing uses localStorage or cookies.
- Bodies are capped at 120 MB (files 40 MB) before reading, at most two KDF/encode/evaluate operations run at once, access logs are off, `Cache-Control: no-store` on every API response, and a strict CSP (`script-src 'self'`).
- FastAPI's default 422 body echoes the submitted input; it is replaced by a message that lists field names only, so a password is never reflected.

**Consequences.** Two UIs share one engine; Streamlit stays for quick checks. Node.js is needed only to build the frontend. The server is a local prototype and must not be exposed publicly: the decode endpoint lets anyone who can reach it test passwords, slowed only by Argon2id cost and the two-slot limit.
