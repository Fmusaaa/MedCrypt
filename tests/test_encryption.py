from __future__ import annotations

import pytest

from core.encryption import decrypt, encrypt, generate_nonce
from core.errors import AuthenticationError, UnsupportedPayloadError
from core.key_derivation import (
    AEAD_LABEL,
    PERMUTATION_LABEL,
    PROFILE_OWASP_MINIMUM,
    PROFILE_PBKDF2_COMPATIBILITY,
    PROFILE_STANDARD,
    derive_master_key,
    derive_protocol_keys,
    profile_from_id,
    validate_new_password,
)


@pytest.fixture(scope="module")
def keys():
    return derive_protocol_keys(derive_master_key("kata-sandi-uji-2026", b"s" * 16, PROFILE_OWASP_MINIMUM))


def test_aes_gcm_round_trip_with_fresh_nonces(keys) -> None:
    first_nonce, second_nonce = generate_nonce(), generate_nonce()
    first = encrypt(b"ekspertise sintetis", keys.aead, first_nonce, b"aad")
    second = encrypt(b"ekspertise sintetis", keys.aead, second_nonce, b"aad")

    assert len(first_nonce) == 12 and first_nonce != second_nonce
    assert first != second
    assert len(first) == len(b"ekspertise sintetis") + 16
    assert decrypt(first, keys.aead, first_nonce, b"aad") == b"ekspertise sintetis"


def test_aes_gcm_rejects_wrong_aad_tag_nonce_and_key(keys) -> None:
    nonce = generate_nonce()
    body = encrypt(b"rahasia", keys.aead, nonce, b"aad-benar")
    tampered = bytearray(body)
    tampered[-1] ^= 1

    with pytest.raises(AuthenticationError):
        decrypt(body, keys.aead, nonce, b"aad-salah")
    with pytest.raises(AuthenticationError):
        decrypt(bytes(tampered), keys.aead, nonce, b"aad-benar")
    with pytest.raises(AuthenticationError):
        decrypt(body, keys.aead, generate_nonce(), b"aad-benar")
    with pytest.raises(AuthenticationError):
        decrypt(body, keys.permutation, nonce, b"aad-benar")
    with pytest.raises(AuthenticationError):
        decrypt(b"terlalu-pendek", keys.aead, nonce, b"aad-benar")


def test_subkeys_are_domain_separated_and_password_sensitive(keys) -> None:
    other = derive_protocol_keys(derive_master_key("kata-sandi-lain-2026", b"s" * 16, PROFILE_OWASP_MINIMUM))
    other_salt = derive_protocol_keys(derive_master_key("kata-sandi-uji-2026", b"t" * 16, PROFILE_OWASP_MINIMUM))

    assert AEAD_LABEL == b"medcrypt/v2/aead" and PERMUTATION_LABEL == b"medcrypt/v2/perm"
    assert len(keys.aead) == len(keys.permutation) == 32
    assert len({keys.aead, keys.permutation, other.aead, other.permutation, other_salt.aead}) == 5


def test_kdf_profiles_meet_owasp_minimum_and_are_bounded() -> None:
    assert PROFILE_OWASP_MINIMUM.memory_cost_kib == 19 * 1024 and PROFILE_OWASP_MINIMUM.time_cost == 2
    assert PROFILE_STANDARD.memory_cost_kib >= PROFILE_OWASP_MINIMUM.memory_cost_kib
    assert PROFILE_STANDARD.time_cost >= PROFILE_OWASP_MINIMUM.time_cost
    assert PROFILE_STANDARD.parallelism == PROFILE_OWASP_MINIMUM.parallelism == 1
    assert profile_from_id(0) is PROFILE_STANDARD and profile_from_id(2) is PROFILE_PBKDF2_COMPATIBILITY
    with pytest.raises(UnsupportedPayloadError):
        profile_from_id(3)


def test_pbkdf2_compatibility_profile_derives_a_distinct_key() -> None:
    argon = derive_master_key("kata-sandi-uji-2026", b"s" * 16, PROFILE_OWASP_MINIMUM)
    pbkdf2 = derive_master_key("kata-sandi-uji-2026", b"s" * 16, PROFILE_PBKDF2_COMPATIBILITY)
    assert len(pbkdf2) == 32 and pbkdf2 != argon


def test_password_policy_requires_twelve_characters() -> None:
    validate_new_password("a" * 12)
    with pytest.raises(ValueError):
        validate_new_password("a" * 11)
    with pytest.raises(ValueError):
        validate_new_password("a" * 2000)
    with pytest.raises(ValueError):
        derive_master_key("", b"s" * 16, PROFILE_OWASP_MINIMUM)
    with pytest.raises(ValueError):
        derive_master_key("kata-sandi-uji-2026", b"pendek", PROFILE_OWASP_MINIMUM)
