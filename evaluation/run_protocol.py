"""Command-line entry point for the MedCrypt evaluation protocol.

Examples::

    # Pipeline check on synthetic phantoms (not publishable results)
    python -m evaluation.run_protocol --synthetic 20 --out results/synthetic

    # NIH ChestX-ray14: 100 Nodule/Mass + 100 No Finding, PA only
    python -m evaluation.run_protocol --images data/nih/images \\
        --nih-data-entry data/nih/Data_Entry_2017.csv \\
        --nih-bbox data/nih/BBox_List_2017.csv --out results/nih --seed 2026
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import time

from core.errors import MedCryptError
from core.key_derivation import PROFILE_OWASP_MINIMUM, PROFILE_STANDARD
from evaluation.dataset import (
    folder_dataset,
    load_nih_bounding_boxes,
    sample_nih_chestxray14,
    synthetic_dataset,
)
from evaluation.protocol import ProtocolSettings, run_protocol, write_outputs


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Jalankan protokol evaluasi MedCrypt v2 (konfigurasi A–D).")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--images", type=Path, help="Folder citra PNG/BMP/TIFF/DICOM publik ter-de-identifikasi.")
    source.add_argument("--synthetic", type=int, metavar="N", help="Gunakan N fantom toraks sintetis.")
    parser.add_argument("--out", type=Path, required=True, help="Folder keluaran CSV, manifest, dan grafik.")
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--size", type=int, default=1024, help="Sisi fantom sintetis (piksel).")
    parser.add_argument("--limit", type=int, help="Batasi jumlah citra folder.")
    parser.add_argument("--nih-data-entry", type=Path, help="Data_Entry_2017.csv untuk pengambilan sampel PA.")
    parser.add_argument("--nih-bbox", type=Path, help="BBox_List_2017.csv untuk uji persentase lesi tersentuh.")
    parser.add_argument("--per-group", type=int, default=100, help="Citra per kelompok (Nodule/Mass, No Finding).")
    parser.add_argument("--payload-sizes", type=int, nargs="+", default=[256, 1024, 4096])
    parser.add_argument("--no-max", action="store_true", help="Lewati payload kapasitas maksimum.")
    parser.add_argument("--no-tamper", action="store_true", help="Lewati uji manipulasi RQ4.")
    parser.add_argument("--no-figures", action="store_true")
    parser.add_argument("--kdf-profile", choices=("owasp-minimum", "standard"), default="owasp-minimum")
    parser.add_argument("--rq5", action="store_true", help="Jalankan model torchxrayvision (dependensi opsional).")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    settings = ProtocolSettings(
        payload_sizes=tuple(args.payload_sizes),
        include_max_payload=not args.no_max,
        seed=args.seed,
        kdf_profile=PROFILE_STANDARD if args.kdf_profile == "standard" else PROFILE_OWASP_MINIMUM,
        run_tamper=not args.no_tamper,
    )
    try:
        if args.synthetic is not None:
            items = synthetic_dataset(args.synthetic, size=args.size, seed=args.seed)
            description = f"synthetic phantoms n={args.synthetic} size={args.size} (bukan citra pasien)"
        else:
            selection = None
            if args.nih_data_entry is not None:
                selection = sample_nih_chestxray14(args.nih_data_entry, per_group=args.per_group, seed=args.seed)
            boxes = load_nih_bounding_boxes(args.nih_bbox) if args.nih_bbox is not None else None
            items = folder_dataset(args.images, selection=selection, lesion_boxes=boxes, limit=args.limit)
            description = f"folder {args.images.name}" + (" (NIH ChestX-ray14 PA sample)" if selection else "")
        predictor = None
        if args.rq5:
            from evaluation.diagnostic_fidelity import load_torchxrayvision_predictor

            predictor = load_torchxrayvision_predictor()

        started = time.perf_counter()

        def progress(index: int, image_id: str) -> None:
            print(f"[{index + 1}] {image_id} ({time.perf_counter() - started:.0f} s)", flush=True)

        result = run_protocol(
            items, settings, dataset_description=description, predictor=predictor, progress=progress
        )
        written = write_outputs(result, args.out, figures=not args.no_figures)
    except (MedCryptError, ValueError, OSError) as error:
        print(f"Evaluasi gagal: {error}", file=sys.stderr)
        return 1

    print(f"\n{result.manifest['image_count']} citra dievaluasi dalam {time.perf_counter() - started:.0f} s.")
    for check in result.acceptance:
        print(f"  {check['rq']} [{check['status']}] {check['criterion']} — {check['measured']}")
    print("Berkas keluaran:")
    for path in written:
        print(f"  {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
