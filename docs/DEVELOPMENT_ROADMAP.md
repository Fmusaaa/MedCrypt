# MedCrypt v2 Roadmap

**Updated:** 2026-11-11 · follows the four phases and gates in `PRD MedCrypt v2.md`.

| Phase | Scope (PRD) | Gate | Status |
| --- | --- | --- | --- |
| 1. Core v2 | Grayscale/16-bit loader, anatomical `roi.py`, 38-byte header, AAD fingerprint (F1, F3–F6) | ROI MSE = 0, mask stable, round trip, JPEG rejected | ✅ done, tested |
| 2. Radiology UI | Expertise form F2, overlay/difference/metrics F8, disclaimer on every page | Demo encode → decode on a chest image | ✅ done on phantoms; demo on a real public image still to rehearse |
| 3. DICOM & batch | `dicom_io.py` F7, evaluation protocol F9, CSV/figures | De-identified DICOM readable; protocol runs from one command | ✅ done (synthetic DICOM, synthetic batch) |
| 4. Journal experiments | NIH ChestX-ray14 200 PA images, A–D, RQ1–RQ5, manuscript | All RQ tables from real data | ⏳ waiting for dataset; RQ5 needs `torchxrayvision` |

## Next actions

1. Download NIH ChestX-ray14 (`Data_Entry_2017.csv`, `BBox_List_2017.csv`, image archives) into `data/nih/` (git-ignored).
2. Run the protocol command in `docs/EVALUATION_PROTOCOL.md` §2 and review the mask overlays for failures.
3. `pip install torchxrayvision` and rerun with `--rq5`.
4. Write the IMRaD manuscript from `results/nih/` (PRD "Rencana publikasi jurnal").

## Open risks (from the PRD)

| Risk | Current mitigation |
| --- | --- |
| Narrow collimation → small RONI | clear capacity error; capacity distribution figure; zlib |
| Otsu failure (obesity, exposure) | mandatory overlay review; record failure rate as a finding |
| Burned-in text besides markers | bright detached components excluded; mention in limitations |
| LSB fragility | lossless-only claim; AES-GCM guarantees detection (100 % in RQ4 tests) |
| RS detects the embedding rate | reported honestly; LSB matching as future work |
| Time before UAS | F1–F6 and F8 are complete; only phase 4 remains |
