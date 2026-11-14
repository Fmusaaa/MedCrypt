"""Regenerate the manuscript figures from measured results and the phantom.

Run from the repository root::

    python -m paper.make_figures

Figures 1 (mask comparison) and 2 (difference maps) are drawn from a fresh
encode of a synthetic phantom; Figures 3–4 are drawn from
``results/synthetic_phantoms/summary.csv``. No number is typed in by hand.
"""

from __future__ import annotations

import csv
from dataclasses import replace
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

from components.image_preview import mask_overlay  # noqa: E402
from core.key_derivation import PROFILE_OWASP_MINIMUM  # noqa: E402
from core.roi import MaskMode, build_mask  # noqa: E402
from services.demo_service import synthetic_chest_phantom  # noqa: E402
from services.encode_service import CONFIG_B, CONFIG_C, CONFIG_D, embed_plaintext  # noqa: E402
from services.image_service import MedicalImage  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "paper" / "figures"
SUMMARY = ROOT / "results" / "synthetic_phantoms" / "summary.csv"
COLOURS = {"A": "#9aa5b1", "B": "#5b8def", "C": "#e8963c", "D": "#1f9d8a"}
PASSWORD = "medcrypt-figure-password"


def _id(number: int) -> str:
    """Indonesian thousands separator (dot)."""

    return f"{number:,}".replace(",", ".")


def _phantom() -> tuple[MedicalImage, object]:
    phantom = synthetic_chest_phantom(1024, seed=2026)
    return MedicalImage(phantom.pixels), phantom


def figure_masks(image: MedicalImage, phantom) -> Path:
    titles = {
        MaskMode.WHOLE_IMAGE: "(a) Seluruh citra (A, B)",
        MaskMode.DARK_THRESHOLD: "(b) Threshold gelap naif (C)",
        MaskMode.ANATOMY: "(c) RONI anatomi MedCrypt (D)",
    }
    figure, axes = plt.subplots(1, 4, figsize=(12, 3.4), dpi=200)
    axes[0].imshow(image.pixels, cmap="gray", vmin=0, vmax=255)
    axes[0].set_title("Fantom toraks PA sintetis", fontsize=9)
    for axis, mode in zip(axes[1:], titles):
        mask = build_mask(image.pixels, 8, mode)
        axis.imshow(mask_overlay(image, mask))
        lung = 100.0 * (mask.roni & phantom.lung_mask).sum() / phantom.lung_mask.sum()
        axis.set_title(f"{titles[mode]}\nRONI {mask.roni_percent:.1f}% · paru di RONI {lung:.0f}%".replace(".", ",", 1), fontsize=9)
    for axis in axes:
        axis.axis("off")
    figure.tight_layout()
    path = OUT / "fig1_mask_comparison.png"
    figure.savefig(path, bbox_inches="tight", pad_inches=0.08)
    plt.close(figure)
    return path


def figure_difference(image: MedicalImage) -> Path:
    payload = np.random.default_rng(1).bytes(4096)
    figure, axes = plt.subplots(1, 3, figsize=(9.6, 3.4), dpi=200)
    for axis, config, label in zip(axes, (CONFIG_B, CONFIG_C, CONFIG_D), ("B", "C", "D")):
        config = replace(config, kdf_profile=PROFILE_OWASP_MINIMUM)
        outcome = embed_plaintext(image, payload, PASSWORD, mask_approved=True, config=config)
        changed = outcome.stego.pixels != image.pixels
        anatomy = build_mask(image.pixels, 8, MaskMode.ANATOMY)
        canvas = np.full((*changed.shape, 3), 255, dtype=np.uint8)
        canvas[anatomy.roi] = (215, 236, 231)
        canvas[changed] = (20, 20, 20)
        canvas[changed & anatomy.roi] = (214, 40, 40)
        axis.imshow(canvas)
        axis.set_title(
            f"Konfigurasi {label}: {_id(int(changed.sum()))} piksel berubah,\n"
            f"{_id(int((changed & anatomy.roi).sum()))} di ROI anatomi (merah)",
            fontsize=9,
        )
        axis.axis("off")
    figure.tight_layout()
    path = OUT / "fig2_difference_maps.png"
    figure.savefig(path, bbox_inches="tight", pad_inches=0.08)
    plt.close(figure)
    return path


def _summary() -> dict[tuple[str, str], dict[str, str]]:
    with SUMMARY.open(newline="", encoding="utf-8") as handle:
        return {(row["config"], row["payload_label"]): row for row in csv.DictReader(handle)}


def _bars(axis, rows, key: str, labels: list[str], ylabel: str, reference: float | None = None) -> None:
    width = 0.2
    for offset, config in enumerate("ABCD"):
        values = [float(rows[(config, label)].get(key) or math.nan) for label in labels]
        positions = [index + (offset - 1.5) * width for index in range(len(labels))]
        axis.bar(positions, values, width, label=config, color=COLOURS[config])
    if reference is not None:
        axis.axhline(reference, color="#444444", linewidth=0.8, linestyle="--")
    axis.set_xticks(range(len(labels)), [f"{label} B" if label != "max" else "maks" for label in labels])
    axis.set_ylabel(ylabel, fontsize=9)
    axis.spines[["top", "right"]].set_visible(False)


def figure_quality(rows) -> Path:
    labels = ["256", "1024", "4096", "max"]
    figure, axes = plt.subplots(1, 2, figsize=(10, 3.6), dpi=200)
    _bars(axes[0], rows, "psnr_db_mean", labels, "PSNR rata-rata (dB)", 50.0)
    axes[0].set_ylim(40, 80)
    axes[0].set_title("(a) Imperceptibility", fontsize=10)
    _bars(axes[1], rows, "roi_pixels_changed_mean", labels, "Piksel ROI berubah (rata-rata, log)")
    axes[1].set_yscale("symlog", linthresh=1)
    for index, label in enumerate(labels):
        if float(rows[("D", label)]["roi_pixels_changed_mean"]) == 0:
            axes[1].annotate("D = 0", (index + 1.5 * 0.2, 0), xytext=(0, 14), textcoords="offset points",
                             ha="center", fontsize=8, color=COLOURS["D"], fontweight="bold",
                             arrowprops={"arrowstyle": "-", "color": COLOURS["D"]})
    axes[1].set_title("(b) Piksel anatomi tersentuh", fontsize=10)
    axes[1].legend(title="Konfigurasi", frameon=False, fontsize=8)
    figure.tight_layout()
    path = OUT / "fig3_quality_roi.png"
    figure.savefig(path, bbox_inches="tight", pad_inches=0.08)
    plt.close(figure)
    return path


def figure_steganalysis(rows) -> Path:
    labels = ["256", "1024", "4096", "max"]
    figure, axes = plt.subplots(1, 2, figsize=(10, 3.6), dpi=200)
    _bars(axes[0], rows, "auc_chi2_p_prefix_max", labels, "AUC", 0.5)
    axes[0].set_ylim(0, 1.05)
    axes[0].set_title("(a) Chi-square prefiks raster", fontsize=10)
    _bars(axes[1], rows, "auc_rs_asymmetry", labels, "AUC", 0.5)
    axes[1].set_ylim(0, 1.05)
    axes[1].set_title("(b) Analisis RS (asimetri)", fontsize=10)
    axes[1].legend(title="Konfigurasi", frameon=False, fontsize=8)
    figure.tight_layout()
    path = OUT / "fig4_steganalysis_auc.png"
    figure.savefig(path, bbox_inches="tight", pad_inches=0.08)
    plt.close(figure)
    return path


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    image, phantom = _phantom()
    rows = _summary()
    for path in (figure_masks(image, phantom), figure_difference(image), figure_quality(rows), figure_steganalysis(rows)):
        print(path.relative_to(ROOT))


if __name__ == "__main__":
    main()
