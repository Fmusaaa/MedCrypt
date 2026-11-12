# MedCrypt v2 Evaluation Protocol and Results

**Date:** 2026-11-11  
**Status:** The pipeline is complete and was run on synthetic phantoms. **The NIH ChestX-ray14 run, which provides the journal results, has not been done yet** (the dataset is not in this repository).

## 1. Design

| Code | Mask | Body position order |
| --- | --- | --- |
| A | whole image | sequential (raster) |
| B | whole image | keyed Fisher–Yates |
| C | naive dark-threshold RONI (`g ≤ T_body`) | keyed Fisher–Yates |
| D | MedCrypt anatomical RONI | keyed Fisher–Yates |

Payloads: 256 B, 1 KB, 4 KB, and the maximum capacity of each configuration and image. Payload bytes are random, seeded per (image, configuration, size), and contain no patient data. KDF: Argon2id OWASP-minimum profile (recorded in the manifest).

| RQ | Measurement | PRD acceptance (config D) |
| --- | --- | --- |
| RQ1 | ROI MSE and ROI pixels changed (anatomical ROI); % of lesion images whose lesion box has any changed pixel | ROI MSE = 0 on 100 % of images |
| RQ2 | PSNR, SSIM, capacity, bpp | PSNR > 50 dB, SSIM ≥ 0.999 at 1 KB |
| RQ3 | Chi-square (full, max raster prefix), RS (rate, asymmetry); AUC cover vs stego; detection rate at p ≥ 0.95 / RS ≥ 0.05 | AUC D < AUC A |
| RQ4 | Wrong password; ROI LSB and upper-bit change; body, header and unused-RONI bit flips; payload transplant; JPEG Q95/Q75; resize 0.9×; Gaussian σ = 1; 1-px crop | 100 % rejected, no wrong data accepted |
| RQ5 | torchxrayvision DenseNet-121 (NIH) probabilities, original vs stego | Same top label 100 %, max \|Δp\| < 0.01 |

## 2. How to run

```bash
# Pipeline check (phantoms; not publishable)
python -m evaluation.run_protocol --synthetic 20 --size 1024 --seed 2026 --out results/synthetic_phantoms

# Journal run: 100 Nodule/Mass + 100 No Finding, View Position PA, one image per patient
python -m evaluation.run_protocol --images data/nih/images \
    --nih-data-entry data/nih/Data_Entry_2017.csv \
    --nih-bbox data/nih/BBox_List_2017.csv \
    --seed 2026 --out results/nih

# Add RQ5 after: pip install torchxrayvision
python -m evaluation.run_protocol ... --rq5
```

Outputs: `results.csv` (one row per image × configuration × payload), `summary.csv`, `tamper.csv`, `acceptance.csv`, `manifest.json` (seed, image list, KDF profile, library versions, thresholds) and `figures/*.png`. The Streamlit page *Evaluasi* runs the same protocol on phantoms or uploaded files.

Notes for the NIH run:

- `BBox_List_2017.csv` boxes exist for only a subset of Nodule/Mass images; the lesion metric uses those that have one.
- ChestX-ray14 PNGs are 8-bit 1024 × 1024 and are already down-sampled and windowed; say so in the paper.
- Some NIH images contain burned-in text; record mask failures from the overlay review as findings (PRD risk table).

## 3. Results on synthetic phantoms (pipeline validation only)

Run: `results/synthetic_phantoms/`, 20 seeded phantoms 1024 × 1024 (10 with a nodule), seed 2026, Argon2id 19 MiB/t=2, Apple M4, manifest timestamp 2026-11-11T17:06:51Z. An earlier run with the same seed took 149 s and gave the same pass/fail outcome; numbers differ slightly between runs because salt and nonce are random per embedding.

**These phantoms are geometric drawings. The numbers prove that the pipeline works and that the acceptance logic is wired correctly; they are not evidence about real radiographs and must not be reported as journal results.**

### Acceptance (configuration D)

| RQ | Status | Measured |
| --- | --- | --- |
| RQ1 | pass | 80/80 embeddings with ROI identical (ROI MSE = 0) |
| RQ2 | pass | 1 KB: PSNR min 71.92 dB, SSIM min 0.999933, 20/20 images had capacity |
| RQ3 chi-square prefix | fail* | 256 B: A 0.500, D 0.500; 1 KB: A 1.000, D 0.500; 4 KB: A 1.000, D 0.500 |
| RQ3 RS | fail | 256 B: A 0.637, D 0.667; 1 KB: A 0.873, D 0.907; 4 KB: A 1.000, D 1.000 |
| RQ4 manipulation | pass | 140/140 rejected |
| RQ4 fragility | pass | 100/100 rejected |
| RQ5 | not evaluated | model not installed |

\* The criterion fails only because at 256 B neither A nor D is detected (both 0.5), so "D < A" is not strictly true.

### Summary (mean over 20 images)

| Config | Payload | Capacity (B) | PSNR (dB) | SSIM min | ROI identical | ROI px changed | Lesion images touched | AUC χ² prefix | AUC RS asym. |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | 1 KB | 131 034 | 71.97 | 0.99996 | 0 % | 878 | 0 % | 1.000 | 0.873 |
| B | 1 KB | 131 034 | 72.01 | 0.99995 | 0 % | 2 664 | 100 % | 0.500 | 0.839 |
| C | 1 KB | 76 882 | 71.98 | 0.99994 | 0 % | 1 667 | 100 % | 0.500 | 0.840 |
| D | 1 KB | 46 150 | 71.98 | 0.99993 | **100 %** | **0** | **0 %** | 0.500 | 0.908 |
| A | max | 131 034 | 51.14 | 0.9932 | 0 % | 337 876 | 100 % | 1.000 | 1.000 |
| D | max | 46 150 (min 40 055) | 55.69 | 0.9967 | **100 %** | **0** | **0 %** | 1.000 | 1.000 |

Full table: `results/synthetic_phantoms/summary.csv`.

### Interpretation (to be re-checked on NIH data)

1. **RQ1.** Only D leaves the anatomy untouched. B and C, despite keyed positions and similar PSNR, change ROI pixels and touch the nodule in every lesion phantom from 1 KB upward. A (sequential) avoids the nodule at small payloads only because it fills the top rows first. PSNR and SSIM barely differ between configurations, which supports the paper's argument that global PSNR cannot show *where* the distortion goes.
2. **RQ3 is a nuanced finding, not a pass.** Keyed positions defeat the raster-prefix chi-square attack (A detected with AUC 1.0 from 1 KB, D at 0.5). RS analysis estimates the global embedding rate and is indifferent to position order, so its AUC is driven by payload size; D is slightly *more* detectable than A because the same bits are concentrated in the smooth background. The honest claim is "keyed positions remove the sequential-embedding signature; they do not hide the embedding rate from RS". Reducing RS detectability needs a smaller payload relative to the image or ±1 embedding (LSB matching), which is future work.
3. **RQ4.** All manipulations and all fragility attacks were rejected with no data released, as required by the AAD design (ADR-008).
4. **Capacity.** D's capacity (40–53 KB at 1024²) far exceeds a typical compressed expertise document (about 0.3–1 KB).
5. **File size.** Stego PNGs at 1 KB are about 0.03 % larger than the cover PNG (557 368 vs 557 224 B mean); measure again on NIH images, where the PRD flagged size growth on flat synthetic images.

## 4. Performance (PRD non-functional requirement)

1024 × 1024 phantom, standard KDF profile, 5 runs, Apple M4:

| Step | Median | Max | PRD target |
| --- | --- | --- | --- |
| Encode without KDF | 0.043 s | 0.053 s | < 3 s |
| Decode without KDF | 0.042 s | 0.043 s | < 3 s |
| Argon2id 64 MiB, t=3 | 0.088 s | 0.096 s | reported separately |
