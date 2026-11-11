from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from core.key_derivation import PROFILE_OWASP_MINIMUM
from services.demo_service import ChestPhantom, synthetic_chest_phantom
from services.encode_service import CONFIG_A, CONFIG_B, CONFIG_C, CONFIG_D, EmbeddingConfig
from services.image_service import MedicalImage

PASSWORD = "kata-sandi-uji-2026"


def fast(config: EmbeddingConfig) -> EmbeddingConfig:
    """Use the OWASP-minimum Argon2id profile (19 MiB, t=2) to keep tests quick.

    The application default stays at 64 MiB / t=3.
    """

    return replace(config, kdf_profile=PROFILE_OWASP_MINIMUM)


@pytest.fixture(scope="session")
def phantom() -> ChestPhantom:
    return synthetic_chest_phantom(256, seed=7)


@pytest.fixture
def cover(phantom: ChestPhantom) -> MedicalImage:
    return MedicalImage(phantom.pixels.copy(), source_format="SYNTHETIC")


@pytest.fixture
def config_d() -> EmbeddingConfig:
    return fast(CONFIG_D)


@pytest.fixture
def baseline_configs() -> tuple[EmbeddingConfig, ...]:
    return fast(CONFIG_A), fast(CONFIG_B), fast(CONFIG_C)


@pytest.fixture
def expertise() -> dict[str, object]:
    return {
        "patient_name": "Pasien Sintetis 01",
        "birth_date": "1980-01-31",
        "sex": "L",
        "medical_record_number": "RM-000123",
        "accession_number": "ACC-2026-0001",
        "modality": "DX",
        "projection": "PA",
        "position": "ERECT",
        "kv": 120.0,
        "mas": 3.2,
        "clinical_info": "Batuk kronis.",
        "description": "Tampak opasitas radioopak bulat di lapangan tengah paru kanan.",
        "impression": "Nodul paru kanan, saran CT toraks.",
        "icd10": "R91",
    }


@pytest.fixture
def password() -> str:
    return PASSWORD


def flip(image: MedicalImage, flat_index: int, bit: int = 1) -> MedicalImage:
    pixels = image.pixels.copy()
    pixels.reshape(-1)[flat_index] ^= pixels.dtype.type(bit)
    return image.with_pixels(pixels)


@pytest.fixture
def rng() -> np.random.Generator:
    return np.random.default_rng(12345)
