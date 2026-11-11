"""Matplotlib figures drawn directly from measured protocol rows."""

from __future__ import annotations

import math
from pathlib import Path
from typing import TYPE_CHECKING, Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402

if TYPE_CHECKING:
    from evaluation.protocol import ProtocolResult

_CONFIGS = ("A", "B", "C", "D")
_COLOURS = {"A": "#9aa5b1", "B": "#5b8def", "C": "#e8963c", "D": "#1f9d8a"}


def _payload_labels(rows: list[dict[str, Any]]) -> list[str]:
    labels = sorted({row["payload_label"] for row in rows if row["payload_label"] != "max"}, key=int)
    return labels + (["max"] if any(row["payload_label"] == "max" for row in rows) else [])


def _grouped_bars(result: "ProtocolResult", key: str, ylabel: str, title: str, reference: float | None = None) -> Figure:
    labels = _payload_labels(result.summary_rows)
    lookup = {(row["config"], row["payload_label"]): row.get(key, math.nan) for row in result.summary_rows}
    figure, axis = plt.subplots(figsize=(7.2, 4.2), dpi=150)
    width = 0.2
    for offset, config in enumerate(_CONFIGS):
        values = [lookup.get((config, label), math.nan) for label in labels]
        positions = [index + (offset - 1.5) * width for index in range(len(labels))]
        axis.bar(positions, values, width, label=f"Konfigurasi {config}", color=_COLOURS[config])
    if reference is not None:
        axis.axhline(reference, color="#444444", linewidth=1, linestyle="--")
    axis.set_xticks(range(len(labels)), [f"{label} B" if label != "max" else "maks" for label in labels])
    axis.set_xlabel("Ukuran payload")
    axis.set_ylabel(ylabel)
    axis.set_title(title)
    axis.legend(frameon=False, fontsize=8)
    axis.spines[["top", "right"]].set_visible(False)
    figure.tight_layout()
    return figure


def psnr_figure(result: "ProtocolResult") -> Figure:
    return _grouped_bars(result, "psnr_db_mean", "PSNR rata-rata (dB)", "Imperceptibility per konfigurasi", 50.0)


def roi_changed_figure(result: "ProtocolResult") -> Figure:
    return _grouped_bars(
        result, "roi_pixels_changed_mean", "Piksel ROI berubah (rata-rata)", "Piksel anatomi yang tersentuh"
    )


def auc_figure(result: "ProtocolResult", detector: str = "rs_asymmetry") -> Figure:
    return _grouped_bars(
        result, f"auc_{detector}", "AUC deteksi", f"Steganalisis ({detector}); 0,5 = tebakan acak", 0.5
    )


def capacity_figure(result: "ProtocolResult") -> Figure:
    """Distribution of configuration-D body capacity across the dataset."""

    capacities: dict[str, float] = {}
    for row in result.rows:
        if row["config"] == "D":
            capacities[row["image_id"]] = row["capacity_bytes"] / 1024.0
    figure, axis = plt.subplots(figsize=(7.2, 4.2), dpi=150)
    axis.hist(list(capacities.values()), bins=min(30, max(5, len(capacities) // 2)), color=_COLOURS["D"])
    axis.set_xlabel("Kapasitas body RONI anatomi (KiB)")
    axis.set_ylabel("Jumlah citra")
    axis.set_title("Distribusi kapasitas konfigurasi D")
    axis.spines[["top", "right"]].set_visible(False)
    figure.tight_layout()
    return figure


def save_figures(result: "ProtocolResult", out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    figures = {
        "psnr_by_configuration.png": psnr_figure(result),
        "roi_pixels_changed.png": roi_changed_figure(result),
        "auc_rs.png": auc_figure(result, "rs_asymmetry"),
        "auc_chi_square_prefix.png": auc_figure(result, "chi2_p_prefix_max"),
        "capacity_distribution.png": capacity_figure(result),
    }
    written: list[Path] = []
    for name, figure in figures.items():
        path = out_dir / name
        figure.savefig(path)
        plt.close(figure)
        written.append(path)
    return written
