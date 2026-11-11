from __future__ import annotations

import csv
import json

import numpy as np
import pytest

from core.key_derivation import PROFILE_OWASP_MINIMUM
from evaluation.dataset import folder_dataset, sample_nih_chestxray14, synthetic_dataset
from evaluation.protocol import ProtocolSettings, rows_to_csv, run_protocol, write_outputs
from evaluation.run_protocol import main
from evaluation.tamper import run_tamper_suite
from services.encode_service import embed_plaintext
from services.image_service import MedicalImage, png_bytes
from tests.conftest import fast


@pytest.fixture(scope="module")
def protocol_result():
    settings = ProtocolSettings(payload_sizes=(256, 1024), include_max_payload=True, seed=7)
    return run_protocol(synthetic_dataset(3, size=256, seed=7), settings, dataset_description="unit test")


def test_tamper_suite_rejects_every_attack(cover, config_d, password) -> None:
    payload = bytes(range(256)) * 2
    encoded = embed_plaintext(cover, payload, password, mask_approved=True, config=config_d)
    other = MedicalImage(np.roll(cover.pixels, 3, axis=1))
    outcomes = run_tamper_suite(encoded, payload, password, rng=np.random.default_rng(0), other_cover=other)

    names = {outcome.attack for outcome in outcomes}
    assert {"wrong_password", "roi_pixel_lsb_flip", "body_bit_flip", "payload_transplant_other_image",
            "jpeg_q95", "jpeg_q75", "resize_0.9x", "gaussian_noise_sigma1", "crop_1px"} <= names
    assert all(outcome.rejected for outcome in outcomes), [o for o in outcomes if not o.rejected]


def test_protocol_measures_all_configurations(protocol_result) -> None:
    rows = protocol_result.rows
    assert {row["config"] for row in rows} == {"A", "B", "C", "D"}
    assert {row["payload_label"] for row in rows} == {"256", "1024", "max"}
    assert all(row["roundtrip_ok"] for row in rows if row["status"] == "ok")
    d_rows = [row for row in rows if row["config"] == "D" and row["status"] == "ok"]
    assert d_rows and all(row["roi_mse"] == 0 and row["roi_pixels_changed"] == 0 for row in d_rows)
    a_max = [row for row in rows if row["config"] == "A" and row["payload_label"] == "max"]
    assert all(row["roi_pixels_changed"] > 0 for row in a_max)


def test_protocol_acceptance_and_manifest(protocol_result) -> None:
    status = {(check["rq"], check["criterion"]): check["status"] for check in protocol_result.acceptance}
    assert status[("RQ1", "MSE ROI = 0 pada 100% citra (konfigurasi D)")] == "pass"
    rq4 = [check for check in protocol_result.acceptance if check["rq"] == "RQ4"]
    assert len(rq4) == 2 and all(check["status"] == "pass" for check in rq4)
    assert any(check["rq"] == "RQ5" and check["status"] == "not_evaluated" for check in protocol_result.acceptance)

    manifest = protocol_result.manifest
    assert manifest["image_count"] == 3 and manifest["seed"] == 7
    assert manifest["kdf_profile"] == PROFILE_OWASP_MINIMUM.name
    assert manifest["image_ids"] == ["phantom_000007", "phantom_000008", "phantom_000009"]


def test_outputs_are_written_without_images(protocol_result, tmp_path) -> None:
    written = write_outputs(protocol_result, tmp_path, figures=True)
    names = {path.name for path in written}

    assert {"results.csv", "summary.csv", "tamper.csv", "acceptance.csv", "manifest.json"} <= names
    assert {"psnr_by_configuration.png", "auc_rs.png", "capacity_distribution.png"} <= names
    assert not any(path.suffix == ".png" for path in tmp_path.iterdir()), "no stego/cover images are saved"
    with (tmp_path / "summary.csv").open() as handle:
        assert len(list(csv.DictReader(handle))) == len(protocol_result.summary_rows)
    assert json.loads((tmp_path / "manifest.json").read_text())["dataset"] == "unit test"
    assert rows_to_csv([{"a": 1}, {"b": 2}]).splitlines() == ["a,b", "1,", ",2"]


def test_cli_runs_on_synthetic_phantoms(tmp_path, capsys) -> None:
    code = main(["--synthetic", "2", "--size", "256", "--out", str(tmp_path), "--no-figures",
                 "--payload-sizes", "256", "--no-max"])
    assert code == 0
    assert "RQ1 [pass]" in capsys.readouterr().out
    assert (tmp_path / "acceptance.csv").is_file()


def test_folder_dataset_and_nih_sampling(tmp_path) -> None:
    images = list(synthetic_dataset(2, size=128, seed=1))
    for item in images:
        (tmp_path / f"{item.image_id}.png").write_bytes(png_bytes(item.image))
    loaded = list(folder_dataset(tmp_path))
    assert [item.image_id for item in loaded] == ["phantom_000001.png", "phantom_000002.png"]
    assert np.array_equal(loaded[0].image.pixels, images[0].image.pixels)

    entry = tmp_path / "Data_Entry_2017.csv"
    lines = ["Image Index,Finding Labels,Follow-up #,Patient ID,Patient Age,Patient Gender,View Position"]
    for index in range(12):
        label = ("Nodule", "Mass|Effusion", "No Finding", "Cardiomegaly")[index % 4]
        view = "AP" if index == 11 else "PA"
        lines.append(f"{index:08d}_000.png,{label},0,{index},50,M,{view}")
    lines.append("00000000_001.png,Nodule,1,0,51,M,PA")
    entry.write_text("\n".join(lines) + "\n")
    first = sample_nih_chestxray14(entry, per_group=2, seed=3)
    assert first == sample_nih_chestxray14(entry, per_group=2, seed=3)
    assert [group for _, group in first] == ["nodule_mass"] * 2 + ["no_finding"] * 2
    with pytest.raises(ValueError):
        sample_nih_chestxray14(entry, per_group=4, seed=3)
