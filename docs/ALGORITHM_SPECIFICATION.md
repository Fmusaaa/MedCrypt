# MedCrypt Algorithm Specification

**Protocol version:** 2 (magic `MDC2`), mask algorithm version 2  
**Date:** 2026-11-11  
**Supersedes:** protocol v1 (`MDC1`). v1 images are not readable by v2 (ADR-007).

## 1. Image model

MedCrypt v2 processes one grayscale channel.

| Input | Handling |
| --- | --- |
| PNG / BMP / TIFF, 8-bit gray | used as is |
| PNG / BMP / TIFF, RGB/RGBA/P | converted with exact integer Rec. 601: `(299R + 587G + 114B + 500) // 1000` |
| PNG / TIFF, 16-bit gray | kept at 16 bits, Bits Stored = 16 |
| DICOM, MONOCHROME1/2, 8 or 16 bits allocated, unsigned, single frame | read with pydicom following Bits Stored; MONOCHROME1 flagged as inverted |
| JPEG, WebP, GIF, multi-frame, signed or colour DICOM, compressed DICOM pixel data | rejected |

Stego output: lossless PNG (8-bit `L` or 16-bit) or DICOM Explicit VR Little Endian. Uploaded stego files must be PNG or DICOM. Size limits: at least 32 px per side, at most 4096 × 4096 px.

## 2. Anatomical ROI/RONI mask (mask version 2)

Every step uses exact integer or boolean arithmetic on bit-0-cleared pixels, so the mask from a stego image equals the mask from its cover.

1. **Canonical gray.** `u = pixel & ~1`; for MONOCHROME1, `u = (2^BitsStored − 1) − u`; `g = u >> (BitsStored − 8)` (8-bit).
2. **Body threshold.** `T_body` = exact-integer Otsu on `g`. Between-class variances are compared as integer fractions; ties go to the lowest level. Foreground `F = g > T_body`.
3. **Body silhouette.** Largest 8-connected component of `F`.
4. **Fill holes** (4-connected background) so the radiolucent lungs join the body.
5. **Span closure.** Fill every row and column between its first and last body pixel. This keeps a lung inside the body when an over-penetrated lateral chest wall connects it to the outside air.
6. **ROI** = closure dilated by a `(2m+1)` square, `m = max(1, round(0.02 · width))`, protecting pleura and rib edges.
7. **Markers.** Other bright components (`F` minus body: R/L markers, labels, detached parts) are dilated by `max(2, round(0.01 · width))` and excluded.
8. **Background threshold.** `T_bg` = Otsu over the pixels with `g ≤ T_body`, which splits direct-exposure air from lung-like intensities.
9. **RONI** = `¬ROI ∧ ¬marker ∧ (g ≤ T_bg)`. Embedding positions are RONI pixel indices in row-major order.

When no foreground exists, the RONI is empty and encoding is refused. The mask is shown as an overlay (ROI green, RONI blue, markers orange) and must be approved before encoding.

**Baselines (evaluation only).** `WHOLE_IMAGE`: every pixel is RONI. `DARK_THRESHOLD`: RONI = `g ≤ T_body`, the naive "dark area" scheme that selects the lung fields.

## 3. Keys

```
master = Argon2id(password, salt16, profile)           (32 bytes)
k_aead = HKDF-SHA256(master, info="medcrypt/v2/aead")  (32 bytes)
k_perm = HKDF-SHA256(master, info="medcrypt/v2/perm")  (32 bytes)
```

| Profile id | Name | Parameters | Use |
| --- | --- | --- | --- |
| 0 | standard | Argon2id 64 MiB, t=3, p=1 | application default |
| 1 | OWASP minimum | Argon2id 19 MiB, t=2, p=1 | tests and batch experiments |
| 2 | compatibility | PBKDF2-HMAC-SHA256, 600 000 iterations | explicit option only |

A decoder can only be asked for one of these three bounded profiles. Encode-side passwords must have at least 12 characters.

## 4. Public header (38 bytes = 304 bits)

| Offset | Field | Size |
| --- | --- | --- |
| 0 | MAGIC `MDC2` | 4 B |
| 4 | version = 2 | 1 B |
| 5 | flags | 1 B |
| 6 | salt | 16 B |
| 22 | AES-GCM nonce | 12 B |
| 34 | body length (ciphertext + tag), big-endian | 4 B |

Flags: bit 0 = 16-bit samples; bits 1–2 = mask mode (0 anatomy, 1 whole image, 2 dark threshold); bit 3 = sequential body positions (baseline A only); bits 4–5 = KDF profile id; bit 6 = MONOCHROME1; bit 7 reserved (must be 0).

The header is written to the first 304 RONI pixels in raster order and is readable without a key, because the salt is needed to derive any key. It holds no patient data. It is not separately MAC'd; it is authenticated through the image fingerprint (§6).

## 5. Plaintext document

```json
{"schema":"medcrypt.expertise.v2","created_at":"<UTC ISO-8601>",
 "expertise":{ patient_name, birth_date, sex, medical_record_number, accession_number,
               modality (DX|CR|CT), projection (PA|AP|LATERAL|RLD),
               position (ERECT|SUPINE|DECUBITUS), kv, mas,
               clinical_info, description, impression, icd10 },
 "dicom_identity":{ "<DICOM keyword>": "<original value>", ... }}
```

Canonical UTF-8 JSON (sorted keys, no whitespace), then `zlib` level 9. On decode, decompression is capped at 1 MiB and the schema is re-validated strictly.

## 6. Image fingerprint (AES-GCM AAD)

```
AAD = SHA-256( "MedCrypt/image-fingerprint/v2\0"
               || pack(">BIIBBB", mask_version, H, W, bits_allocated, bits_stored, inverted)
               || header38
               || pixels_LE with bit 0 cleared at exactly the 304 + 8·body_length embedding positions )
```

Only those LSBs may change, so the fingerprint is identical before and after embedding and has no circular dependency on the ciphertext. Any other change (a ROI pixel, an unused RONI pixel, a marker pixel, an upper bit of an embedding pixel, any header bit, or moving the LSB plane to another image) changes the AAD, and AES-GCM rejects the body.

## 7. Embedding

1. Compute the mask; `C` = RONI positions (raster order). Require `|C| ≥ 304 + 8·L`, where `L = |plaintext| + 16`. Capacity in bytes = `(|C| − 304) // 8`.
2. Fresh salt and nonce; derive `k_aead`, `k_perm`.
3. Header positions = `C[0:304]`. Body positions = the first `8L` outputs of a partial Fisher–Yates shuffle of `C[304:]`, using an unbiased (rejection-sampled) HMAC-SHA256 counter CSPRNG keyed with `k_perm` and labelled `MedCrypt/fisher-yates/v2`.
4. `AAD` = fingerprint (§6); `body = AES-256-GCM(k_aead, nonce, plaintext, AAD)`.
5. Write header and body bits MSB-first into bit 0 of their positions.

## 8. Extraction

Recompute the mask → read the header from `C[0:304]` → check magic, version, reserved bit, mask mode, depth and polarity → resolve the KDF profile → bound `8L ≤ |C| − 304` → derive keys → rebuild body positions → recompute the AAD → AES-GCM decrypt → decompress → validate. Every authentication failure yields one fixed message: *"password salah, atau citra/payload telah berubah"*.

## 9. Metrics

- PSNR `= 10·log10(MAX² / MSE)` with `MAX = 2^BitsStored − 1`; SSIM from scikit-image with the same data range.
- MSE ROI and ROI pixels changed (anatomical ROI), cover/stego PNG size, bits per pixel, timing with the KDF reported separately.
- Chi-square attack (Westfeld & Pfitzmann 1999), full image and maximum over raster prefixes (1 %, 2 %, 5 %…100 %).
- RS analysis (Fridrich, Goljan & Du 2001), mask `[0 1 1 0]` on horizontal groups of 4: estimated rate and the asymmetry `(R−M − S−M) − (RM − SM)`.
- AUC by Mann–Whitney U over cover vs stego scores; p-values are rounded to 6 decimals before ranking.
