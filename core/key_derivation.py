"""Password derivation and domain-separated key material for MedCrypt v2."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
from typing import Final

from config import (
    AES_KEY_BYTES,
    ARGON2_MINIMUM_MEMORY_KIB,
    ARGON2_MINIMUM_TIME_COST,
    ARGON2_PARALLELISM,
    ARGON2_STANDARD_MEMORY_KIB,
    ARGON2_STANDARD_TIME_COST,
    MAX_PASSWORD_BYTES,
    MIN_PASSWORD_CHARS,
    PBKDF2_ITERATIONS,
    SALT_BYTES,
)
from core.errors import DependencyUnavailableError, UnsupportedPayloadError

ARGON2ID: Final[str] = "argon2id"
PBKDF2_SHA256: Final[str] = "pbkdf2-sha256"

AEAD_LABEL: Final[bytes] = b"medcrypt/v2/aead"
PERMUTATION_LABEL: Final[bytes] = b"medcrypt/v2/perm"


@dataclass(frozen=True, slots=True)
class KDFProfile:
    """A fixed, versioned password-KDF setting identified by two header bits.

    The 38-byte public header has no room for free-form KDF parameters, so a
    decoder can only ever be asked for one of these bounded profiles.
    """

    profile_id: int
    name: str
    algorithm: str
    time_cost: int
    memory_cost_kib: int
    parallelism: int
    iterations: int


PROFILE_STANDARD: Final[KDFProfile] = KDFProfile(
    0,
    "argon2id-64MiB-t3-p1",
    ARGON2ID,
    ARGON2_STANDARD_TIME_COST,
    ARGON2_STANDARD_MEMORY_KIB,
    ARGON2_PARALLELISM,
    0,
)
PROFILE_OWASP_MINIMUM: Final[KDFProfile] = KDFProfile(
    1,
    "argon2id-19MiB-t2-p1",
    ARGON2ID,
    ARGON2_MINIMUM_TIME_COST,
    ARGON2_MINIMUM_MEMORY_KIB,
    ARGON2_PARALLELISM,
    0,
)
PROFILE_PBKDF2_COMPATIBILITY: Final[KDFProfile] = KDFProfile(
    2, "pbkdf2-sha256-600k", PBKDF2_SHA256, 0, 0, 0, PBKDF2_ITERATIONS
)

_PROFILES: Final[dict[int, KDFProfile]] = {
    profile.profile_id: profile
    for profile in (PROFILE_STANDARD, PROFILE_OWASP_MINIMUM, PROFILE_PBKDF2_COMPATIBILITY)
}


def profile_from_id(profile_id: int) -> KDFProfile:
    """Resolve an untrusted header profile id to a bounded profile."""

    try:
        return _PROFILES[profile_id]
    except KeyError as exc:
        raise UnsupportedPayloadError("Profil KDF pada header tidak didukung.") from exc


@dataclass(frozen=True, slots=True)
class ProtocolKeys:
    """Independent subkeys; the AEAD key never drives the permutation."""

    aead: bytes
    permutation: bytes


def validate_new_password(password: str) -> None:
    """Enforce the encode-side password policy (at least 12 characters)."""

    if not isinstance(password, str) or len(password) < MIN_PASSWORD_CHARS:
        raise ValueError(f"Password minimal {MIN_PASSWORD_CHARS} karakter.")
    if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise ValueError("Password melebihi batas panjang yang didukung.")


def _password_bytes(password: str) -> bytes:
    if not isinstance(password, str) or not password:
        raise ValueError("Password tidak boleh kosong.")
    encoded = password.encode("utf-8")
    if len(encoded) > MAX_PASSWORD_BYTES:
        raise ValueError("Password melebihi batas panjang yang didukung.")
    return encoded


def derive_master_key(password: str, salt: bytes, profile: KDFProfile) -> bytes:
    """Derive the 256-bit master key; the password itself is never stored."""

    if len(salt) != SALT_BYTES:
        raise ValueError("MedCrypt v2 membutuhkan salt KDF 16 byte.")
    secret = _password_bytes(password)

    if profile.algorithm == ARGON2ID:
        try:
            from argon2.low_level import Type, hash_secret_raw
        except ImportError as exc:  # pragma: no cover - environment dependent
            raise DependencyUnavailableError("argon2-cffi dibutuhkan untuk MedCrypt.") from exc
        return hash_secret_raw(
            secret=secret,
            salt=salt,
            time_cost=profile.time_cost,
            memory_cost=profile.memory_cost_kib,
            parallelism=profile.parallelism,
            hash_len=AES_KEY_BYTES,
            type=Type.ID,
        )
    if profile.algorithm == PBKDF2_SHA256:
        return hashlib.pbkdf2_hmac("sha256", secret, salt, profile.iterations, dklen=AES_KEY_BYTES)
    raise UnsupportedPayloadError("Profil KDF tidak didukung.")


def derive_subkey(master_key: bytes, label: bytes) -> bytes:
    """Derive a context-separated 256-bit key using HKDF-SHA256."""

    if len(master_key) != AES_KEY_BYTES:
        raise ValueError("Master key harus 32 byte.")
    try:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise DependencyUnavailableError("cryptography dibutuhkan untuk MedCrypt.") from exc
    return HKDF(algorithm=hashes.SHA256(), length=AES_KEY_BYTES, salt=None, info=label).derive(
        master_key
    )


def derive_protocol_keys(master_key: bytes) -> ProtocolKeys:
    """Return the independent AEAD and permutation keys."""

    return ProtocolKeys(
        aead=derive_subkey(master_key, AEAD_LABEL),
        permutation=derive_subkey(master_key, PERMUTATION_LABEL),
    )
