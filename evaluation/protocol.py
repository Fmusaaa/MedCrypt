"""Batch evaluation protocol: configurations A–D over a set of radiographs.

Every number produced here is measured from an image that was actually
encoded in this run. Nothing is estimated, interpolated, or filled in.
"""

from __future__ import annotations

import csv
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
import importlib.metadata
import io
import json
import math
from pathlib import Path
import platform
from typing import Any

import numpy as np

from config import GCM_TAG_BYTES, HEADER_BITS, PROTOCOL_VERSION
from core.errors import InsufficientCapacityError, MedCryptError
from core.key_derivation import PROFILE_OWASP_MINIMUM, KDFProfile
from core.roi import MaskMode, build_mask
from evaluation.dataset import DatasetItem
from evaluation.diagnostic_fidelity import MAX_ABS_DELTA_LIMIT, Predictor, compare_predictions
from evaluation.metrics import bits_per_pixel, changed_pixels, mse, psnr, region_mse, ssim
from evaluation.steganalysis import chi_square_attack, chi_square_max_prefix, roc_auc, rs_analysis
from evaluation.tamper import run_tamper_suite
from services.decode_service import extract_plaintext
from services.encode_service import (
    CONFIG_A,
    CONFIG_B,
    CONFIG_C,
    CONFIG_D,
    EmbeddingConfig,
    embed_plaintext,
    inspect_capacity,
)
from services.image_service import MedicalImage, png_bytes

CONFIGURATIONS: tuple[EmbeddingConfig, ...] = (CONFIG_A, CONFIG_B, CONFIG_C, CONFIG_D)
CONFIGURATION_LABELS = {
    "A": "Seluruh citra, sekuensial",
    "B": "Seluruh citra, acak berbasis kunci",
    "C": "RONI threshold gelap (naif), acak",
    "D": "RONI anatomi MedCrypt, acak",
}
# Not a secret: experiments encrypt random bytes, never patient data.
EVALUATION_PASSWORD = "medcrypt-evaluation-password"
PSNR_LIMIT_DB = 50.0
SSIM_LIMIT = 0.999
_DETECTORS = ("chi2_p_full", "chi2_p_prefix_max", "rs_estimated_rate", "rs_asymmetry")
# Fixed decision thresholds for the reported detection rates.
CHI2_DETECTION_P = 0.95
RS_DETECTION_RATE = 0.05
# Chi-square probabilities are ranked at this resolution so that differences
# far below any usable decision threshold (1e-200 versus 0) do not count as a
# detection when the AUC is computed.
_P_VALUE_DECIMALS = 6
Progress = Callable[[int, str], None]


@dataclass(frozen=True, slots=True)
class ProtocolSettings:
    payload_sizes: tuple[int, ...] = (256, 1024, 4096)
    include_max_payload: bool = True
    seed: int = 2026
    kdf_profile: KDFProfile = PROFILE_OWASP_MINIMUM
    run_tamper: bool = True
    tamper_payload_bytes: int = 1024
    acceptance_payload_bytes: int = 1024


@dataclass(slots=True)
class ProtocolResult:
    rows: list[dict[str, Any]] = field(default_factory=list)
    tamper_rows: list[dict[str, Any]] = field(default_factory=list)
    summary_rows: list[dict[str, Any]] = field(default_factory=list)
    acceptance: list[dict[str, Any]] = field(default_factory=list)
    manifest: dict[str, Any] = field(default_factory=dict)


def _steganalysis(pixels: np.ndarray) -> dict[str, float]:
    rs = rs_analysis(pixels)
    return {
        "chi2_p_full": round(chi_square_attack(pixels).p_embedding, _P_VALUE_DECIMALS),
        "chi2_p_prefix_max": round(chi_square_max_prefix(pixels), _P_VALUE_DECIMALS),
        "rs_estimated_rate": rs.estimated_rate,
        "rs_asymmetry": rs.asymmetry,
    }


def _lesion_region(shape: tuple[int, int], boxes: Iterable[tuple[int, int, int, int]]) -> np.ndarray:
    region = np.zeros(shape, dtype=bool)
    for x, y, width, height in boxes:
        region[max(0, y) : max(0, y + height), max(0, x) : max(0, x + width)] = True
    return region


def _evaluate_image(
    index: int,
    item: DatasetItem,
    settings: ProtocolSettings,
    previous_cover: MedicalImage | None,
    predictor: Predictor | None,
    result: ProtocolResult,
) -> None:
    cover = item.image
    pixels = cover.pixels
    data_range = float(cover.max_value)
    anatomy = build_mask(pixels, cover.bits_stored, MaskMode.ANATOMY, cover.inverted)
    lesion = _lesion_region(pixels.shape, item.lesion_boxes) if item.lesion_boxes else None
    cover_scores = _steganalysis(pixels)
    cover_png = len(png_bytes(cover))
    base = {
        "image_id": item.image_id,
        "group": item.group,
        "width": cover.width,
        "height": cover.height,
        "bits_stored": cover.bits_stored,
        "anatomy_roi_coverage_percent": anatomy.roi_coverage_percent,
        "anatomy_roni_percent": anatomy.roni_percent,
    }

    for config_index, template in enumerate(CONFIGURATIONS):
        config = replace(template, kdf_profile=settings.kdf_profile)
        preview = inspect_capacity(cover, config.mask_mode)
        sizes: list[tuple[str, int]] = [(str(size), size) for size in settings.payload_sizes]
        if settings.include_max_payload and preview.max_plaintext_bytes > 0:
            sizes.append(("max", preview.max_plaintext_bytes))
        for size_index, (label, size) in enumerate(sizes):
            row = dict(base)
            row.update(
                config=config.code,
                payload_label=label,
                payload_bytes=size,
                body_bytes=size + GCM_TAG_BYTES,
                roni_pixels=preview.roni_pixels,
                capacity_bytes=preview.body_capacity_bytes,
            )
            payload = np.random.default_rng([settings.seed, index, config_index, size_index]).bytes(size)
            try:
                encoded = embed_plaintext(
                    cover, payload, EVALUATION_PASSWORD, mask_approved=True, config=config
                )
            except InsufficientCapacityError:
                row["status"] = "insufficient_capacity"
                result.rows.append(row)
                continue
            stego = encoded.stego.pixels
            try:
                decoded = extract_plaintext(encoded.stego, EVALUATION_PASSWORD, mask_mode=config.mask_mode)
                roundtrip_ok = decoded.plaintext == payload
            except MedCryptError:
                roundtrip_ok = False
            scores = _steganalysis(stego)
            row.update(
                status="ok",
                roundtrip_ok=roundtrip_ok,
                embedding_rate_percent=100.0 * encoded.body_bytes * 8 / max(1, preview.roni_pixels - HEADER_BITS),
                bpp=bits_per_pixel(encoded.body_bytes * 8 + HEADER_BITS, pixels.size),
                mse=mse(pixels, stego),
                psnr_db=psnr(pixels, stego, data_range),
                ssim=ssim(pixels, stego, data_range),
                roi_mse=region_mse(pixels, stego, anatomy.roi),
                roi_pixels_changed=changed_pixels(pixels, stego, anatomy.roi),
                pixels_changed=changed_pixels(pixels, stego),
                processing_seconds=encoded.processing_seconds,
                kdf_seconds=encoded.kdf_seconds,
                cover_png_bytes=cover_png,
                stego_png_bytes=len(png_bytes(encoded.stego)),
            )
            if lesion is not None:
                touched = changed_pixels(pixels, stego, lesion)
                row["lesion_pixels_changed"] = touched
                row["lesion_pixels_changed_percent"] = 100.0 * touched / int(lesion.sum())
            for name in _DETECTORS:
                row[f"cover_{name}"] = cover_scores[name]
                row[f"stego_{name}"] = scores[name]
            if predictor is not None:
                fidelity = compare_predictions(predictor, pixels, stego)
                row["rq5_top_label_original"] = fidelity.top_label_original
                row["rq5_top_label_same"] = fidelity.top_label_same
                row["rq5_max_abs_delta"] = fidelity.max_abs_delta
            result.rows.append(row)

            if (
                settings.run_tamper
                and config.code == "D"
                and size == settings.tamper_payload_bytes
                and label != "max"
            ):
                rng = np.random.default_rng([settings.seed, index, 9_999])
                for outcome in run_tamper_suite(
                    encoded, payload, EVALUATION_PASSWORD, rng=rng, other_cover=previous_cover
                ):
                    result.tamper_rows.append(
                        {
                            "image_id": item.image_id,
                            "attack": outcome.attack,
                            "category": outcome.category,
                            "rejected": outcome.rejected,
                            "detail": outcome.detail,
                        }
                    )


def _finite(values: list[float]) -> list[float]:
    return [value for value in values if isinstance(value, (int, float)) and math.isfinite(value)]


def _mean(values: list[float]) -> float:
    cleaned = _finite(values)
    return float(np.mean(cleaned)) if cleaned else math.nan


def _summarize(result: ProtocolResult) -> None:
    keys = sorted(
        {(row["config"], row["payload_label"]) for row in result.rows},
        key=lambda key: (key[0], math.inf if key[1] == "max" else int(key[1])),
    )
    image_count = len({row["image_id"] for row in result.rows})
    for config, label in keys:
        group = [row for row in result.rows if row["config"] == config and row["payload_label"] == label]
        ok = [row for row in group if row["status"] == "ok"]
        summary: dict[str, Any] = {
            "config": config,
            "payload_label": label,
            "images": image_count,
            "embedded": len(ok),
            "insufficient_capacity": len(group) - len(ok),
        }
        if ok:
            psnr_values = [row["psnr_db"] for row in ok]
            ssim_values = [row["ssim"] for row in ok]
            summary.update(
                roundtrip_ok_percent=100.0 * sum(row["roundtrip_ok"] for row in ok) / len(ok),
                capacity_bytes_mean=_mean([row["capacity_bytes"] for row in ok]),
                capacity_bytes_min=min(row["capacity_bytes"] for row in ok),
                bpp_mean=_mean([row["bpp"] for row in ok]),
                psnr_db_mean=_mean(psnr_values),
                psnr_db_min=min(psnr_values),
                ssim_mean=_mean(ssim_values),
                ssim_min=min(ssim_values),
                roi_mse_max=max(row["roi_mse"] for row in ok),
                roi_identical_percent=100.0 * sum(row["roi_mse"] == 0 for row in ok) / len(ok),
                roi_pixels_changed_mean=_mean([row["roi_pixels_changed"] for row in ok]),
                processing_seconds_mean=_mean([row["processing_seconds"] for row in ok]),
            )
            with_lesion = [row for row in ok if "lesion_pixels_changed" in row]
            if with_lesion:
                summary["lesion_images"] = len(with_lesion)
                summary["lesion_touched_percent"] = (
                    100.0 * sum(row["lesion_pixels_changed"] > 0 for row in with_lesion) / len(with_lesion)
                )
            for name in _DETECTORS:
                summary[f"auc_{name}"] = roc_auc(
                    np.array([row[f"cover_{name}"] for row in ok]),
                    np.array([row[f"stego_{name}"] for row in ok]),
                )
            for name, column, limit in (
                ("chi2_prefix", "chi2_p_prefix_max", CHI2_DETECTION_P),
                ("rs", "rs_estimated_rate", RS_DETECTION_RATE),
            ):
                summary[f"detection_rate_{name}_percent"] = (
                    100.0 * sum(row[f"stego_{column}"] >= limit for row in ok) / len(ok)
                )
                summary[f"false_positive_rate_{name}_percent"] = (
                    100.0 * sum(row[f"cover_{column}"] >= limit for row in ok) / len(ok)
                )
            if any("rq5_max_abs_delta" in row for row in ok):
                scored = [row for row in ok if "rq5_max_abs_delta" in row]
                summary["rq5_top_label_same_percent"] = (
                    100.0 * sum(row["rq5_top_label_same"] for row in scored) / len(scored)
                )
                summary["rq5_max_abs_delta_max"] = max(row["rq5_max_abs_delta"] for row in scored)
        result.summary_rows.append(summary)


def _criterion(rq: str, text: str, passed: bool | None, measured: str) -> dict[str, Any]:
    status = "not_evaluated" if passed is None else "pass" if passed else "fail"
    return {"rq": rq, "criterion": text, "status": status, "measured": measured}


def _acceptance(result: ProtocolResult, settings: ProtocolSettings) -> None:
    """Evaluate the PRD acceptance criteria for configuration D from measured rows."""

    d_ok = [row for row in result.rows if row["config"] == "D" and row["status"] == "ok"]
    checks = result.acceptance
    if d_ok:
        identical = sum(row["roi_mse"] == 0 for row in d_ok)
        checks.append(
            _criterion(
                "RQ1",
                "MSE ROI = 0 pada 100% citra (konfigurasi D)",
                identical == len(d_ok),
                f"{identical}/{len(d_ok)} penyisipan dengan ROI identik",
            )
        )
    else:
        checks.append(_criterion("RQ1", "MSE ROI = 0 pada 100% citra (konfigurasi D)", None, "tidak ada penyisipan D"))

    label = str(settings.acceptance_payload_bytes)
    at_size = [row for row in d_ok if row["payload_label"] == label]
    attempted = [row for row in result.rows if row["config"] == "D" and row["payload_label"] == label]
    if at_size:
        worst_psnr = min(row["psnr_db"] for row in at_size)
        worst_ssim = min(row["ssim"] for row in at_size)
        checks.append(
            _criterion(
                "RQ2",
                f"PSNR > {PSNR_LIMIT_DB:g} dB dan SSIM >= {SSIM_LIMIT} pada payload {label} B",
                worst_psnr > PSNR_LIMIT_DB and worst_ssim >= SSIM_LIMIT,
                f"PSNR min {worst_psnr:.2f} dB, SSIM min {worst_ssim:.6f}, "
                f"{len(at_size)}/{len(attempted)} citra memiliki kapasitas cukup",
            )
        )
    else:
        checks.append(_criterion("RQ2", f"PSNR/SSIM pada payload {label} B", None, "tidak ada penyisipan D"))

    by_key = {(row["config"], row["payload_label"]): row for row in result.summary_rows}
    for name in _DETECTORS:
        comparisons = []
        for size in settings.payload_sizes:
            a, d = by_key.get(("A", str(size))), by_key.get(("D", str(size)))
            if a and d and f"auc_{name}" in a and f"auc_{name}" in d:
                comparisons.append((size, a[f"auc_{name}"], d[f"auc_{name}"]))
        valid = [c for c in comparisons if math.isfinite(c[1]) and math.isfinite(c[2])]
        checks.append(
            _criterion(
                "RQ3",
                f"AUC D < AUC A ({name})",
                all(d < a for _, a, d in valid) if valid else None,
                "; ".join(f"{size} B: A={a:.3f}, D={d:.3f}" for size, a, d in valid) or "tidak ada data",
            )
        )

    for category, text in (
        ("manipulation", "Manipulasi (piksel ROI, bit body, pindah payload, password salah) ditolak 100%"),
        ("fragility", "Kerusakan (JPEG, resize, noise, crop) terdeteksi 100%"),
    ):
        attacks = [row for row in result.tamper_rows if row["category"] == category]
        rejected = sum(row["rejected"] for row in attacks)
        checks.append(
            _criterion(
                "RQ4",
                text,
                rejected == len(attacks) if attacks else None,
                f"{rejected}/{len(attacks)} percobaan ditolak" if attacks else "tidak dijalankan",
            )
        )

    scored = [row for row in d_ok if "rq5_max_abs_delta" in row]
    if scored:
        same = sum(row["rq5_top_label_same"] for row in scored)
        worst = max(row["rq5_max_abs_delta"] for row in scored)
        checks.append(
            _criterion(
                "RQ5",
                f"Label teratas sama 100% dan maks |Δp| < {MAX_ABS_DELTA_LIMIT}",
                same == len(scored) and worst < MAX_ABS_DELTA_LIMIT,
                f"label sama {same}/{len(scored)}, maks |Δp| = {worst:.6f}",
            )
        )
    else:
        checks.append(
            _criterion("RQ5", "Fidelitas diagnostik model pretrained", None, "model tidak dijalankan")
        )


def _versions() -> dict[str, str]:
    versions = {"python": platform.python_version(), "platform": platform.platform()}
    for package in ("numpy", "scipy", "Pillow", "scikit-image", "cryptography", "argon2-cffi", "pydicom"):
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = "not installed"
    return versions


def run_protocol(
    items: Iterable[DatasetItem],
    settings: ProtocolSettings | None = None,
    *,
    dataset_description: str = "unspecified",
    predictor: Predictor | None = None,
    progress: Progress | None = None,
) -> ProtocolResult:
    """Run configurations A–D on every image and derive summaries from the rows."""

    settings = settings or ProtocolSettings()
    result = ProtocolResult()
    image_ids: list[str] = []
    previous_cover: MedicalImage | None = None
    for index, item in enumerate(items):
        if progress is not None:
            progress(index, item.image_id)
        _evaluate_image(index, item, settings, previous_cover, predictor, result)
        image_ids.append(item.image_id)
        previous_cover = item.image
    if not image_ids:
        raise ValueError("Dataset evaluasi kosong.")
    _summarize(result)
    _acceptance(result, settings)
    result.manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "medcrypt_protocol_version": PROTOCOL_VERSION,
        "dataset": dataset_description,
        "seed": settings.seed,
        "payload_sizes": list(settings.payload_sizes),
        "include_max_payload": settings.include_max_payload,
        "kdf_profile": settings.kdf_profile.name,
        "detection_thresholds": {"chi2_p_prefix_max": CHI2_DETECTION_P, "rs_estimated_rate": RS_DETECTION_RATE},
        "tamper_payload_bytes": settings.tamper_payload_bytes if settings.run_tamper else None,
        "rq5_model_run": predictor is not None,
        "configurations": CONFIGURATION_LABELS,
        "image_count": len(image_ids),
        "image_ids": image_ids,
        "versions": _versions(),
        "note": (
            "Salt dan nonce dibangkitkan acak pada setiap penyisipan, sehingga posisi bit berbeda "
            "antar-eksekusi; seed mengendalikan pengambilan sampel, isi payload, dan derau uji."
        ),
    }
    return result


def rows_to_csv(rows: list[dict[str, Any]]) -> str:
    """Serialize rows with the union of their keys, in first-seen order."""

    columns: list[str] = []
    for row in rows:
        for key in row:
            if key not in columns:
                columns.append(key)
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue()


def write_outputs(result: ProtocolResult, out_dir: Path, *, figures: bool = True) -> list[Path]:
    """Write CSV/JSON results (measurements only — never images or payloads)."""

    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name, rows in (
        ("results.csv", result.rows),
        ("summary.csv", result.summary_rows),
        ("tamper.csv", result.tamper_rows),
        ("acceptance.csv", result.acceptance),
    ):
        if rows:
            path = out_dir / name
            path.write_text(rows_to_csv(rows), encoding="utf-8")
            written.append(path)
    manifest = out_dir / "manifest.json"
    manifest.write_text(json.dumps(result.manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    written.append(manifest)
    if figures:
        from evaluation.plots import save_figures

        written.extend(save_figures(result, out_dir / "figures"))
    return written
