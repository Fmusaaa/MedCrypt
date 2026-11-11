"""AES-256-GCM authenticated encryption for MedCrypt payloads."""

from __future__ import annotations

import secrets

from config import AES_KEY_BYTES, GCM_NONCE_BYTES, GCM_TAG_BYTES
from core.errors import AuthenticationError, DependencyUnavailableError

_FAILURE_MESSAGE = (
    "Autentikasi gagal: password salah, atau citra/payload telah berubah. "
    "Tidak ada data yang dipulihkan."
)


def _aesgcm(key: bytes):
    if len(key) != AES_KEY_BYTES:
        raise ValueError("AES-256-GCM membutuhkan kunci 32 byte.")
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise DependencyUnavailableError("cryptography dibutuhkan untuk MedCrypt.") from exc
    return AESGCM(key)


def generate_nonce() -> bytes:
    """Return a fresh cryptographically random 96-bit nonce."""

    return secrets.token_bytes(GCM_NONCE_BYTES)


def encrypt(plaintext: bytes, key: bytes, nonce: bytes, associated_data: bytes) -> bytes:
    """Return ``ciphertext || tag``; the nonce travels in the public header.

    The caller must supply a nonce from :func:`generate_nonce` and must never
    reuse it under the same key.
    """

    if len(nonce) != GCM_NONCE_BYTES:
        raise ValueError("Nonce AES-GCM harus 12 byte.")
    return _aesgcm(key).encrypt(nonce, plaintext, associated_data)


def decrypt(body: bytes, key: bytes, nonce: bytes, associated_data: bytes) -> bytes:
    """Authenticate and decrypt a body; never yield partial plaintext."""

    if len(nonce) != GCM_NONCE_BYTES or len(body) < GCM_TAG_BYTES:
        raise AuthenticationError(_FAILURE_MESSAGE)
    cipher = _aesgcm(key)
    try:
        from cryptography.exceptions import InvalidTag
    except ImportError as exc:  # pragma: no cover - handled by _aesgcm
        raise DependencyUnavailableError("cryptography dibutuhkan untuk MedCrypt.") from exc
    try:
        return cipher.decrypt(nonce, body, associated_data)
    except InvalidTag as exc:
        raise AuthenticationError(_FAILURE_MESSAGE) from exc
