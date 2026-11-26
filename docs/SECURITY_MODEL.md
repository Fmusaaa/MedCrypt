# MedCrypt Security Model and Limitations (protocol v2)

## Protected assets and guarantees

- **Confidentiality:** the expertise record and the original DICOM identity tags are readable only with the password (AES-256-GCM, Argon2id-derived key).
- **Integrity and binding:** decryption succeeds only if the image is exactly the one that was encoded. Every pixel bit except the LSBs that carry the payload, plus the public header, is covered by the AES-GCM AAD. A changed ROI pixel, a changed header, or a payload moved to another image is rejected.
- **Diagnostic preservation:** with the anatomical mask, no pixel inside the ROI or marker regions changes; RONI pixels change by at most one intensity level.

## Attacker model

An attacker may hold the stego file, read the public header (salt, nonce, length, flags), modify pixels, craft headers, or guess passwords offline. Defences: per-payload salt and nonce, Argon2id (64 MiB, t=3 by default) to slow guessing, fixed KDF profiles so a crafted header cannot demand unbounded work, a 4 MiB body cap, a 1 MiB decompression cap, and one undifferentiated error message for every authentication failure.

Password strength remains essential: a weak password can be guessed offline from the public salt. The 12-character minimum is a floor, not a guarantee.

## What is deliberately public

- That an image carries a MedCrypt payload (the `MDC2` header is readable without a key).
- The payload length, KDF profile, bit depth and mask mode.
- The approximate embedding rate, which RS analysis can estimate (see EVALUATION_PROTOCOL §3). MedCrypt does not claim undetectability.

## Explicit non-guarantees

- No robustness to JPEG, resize, crop, rotation, filtering, noise or editing. Such changes make decoding fail; they never yield wrong data.
- The anatomical RONI is a computed candidate, not a clinical determination; operator review is required.
- LSB embedding is not reversible: RONI bit 0 changes permanently (outside the body only).
- DICOM de-identification removes direct identifier tags only. UIDs and dates are not remapped, private tags are removed, burned-in pixel text is not removed.
- Not a medical device, not integrated with PACS or SATUSEHAT, and not a key-management or access-control system.

## Web server boundary

The FastAPI server binds to 127.0.0.1 by default and is a local prototype, not a public service. Anyone who can reach `/api/decode` can try passwords against a stego file they hold, slowed only by Argon2id and a two-slot concurrency limit; exposing it on a network would need authentication and rate limiting that are out of scope. The server keeps no state between requests, writes nothing to disk, logs no request bodies (access logs are off), never echoes submitted values in validation errors, and sends a strict Content-Security-Policy. The browser keeps results only in page memory.

## Data handling

No password, plaintext, key, payload or image is written to disk or logged by the application. Session state holds only the last cover/stego images, mask and metrics, and is cleared by "Hapus sesi lokal" (Streamlit) or "Hapus sesi" / a page reload (web app). The evaluation CLI writes measurements and figures only, using random payload bytes. Only public de-identified datasets and synthetic phantoms may be used.
