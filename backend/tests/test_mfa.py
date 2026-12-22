from cryptography.fernet import Fernet

from backend.app.mfa import (
    decrypt_secret,
    encrypt_secret,
    generate_recovery_codes,
    make_totp_code,
    recovery_code_digest,
    verify_totp,
)


def test_totp_matches_rfc_sha1_six_digit_vector_and_rejects_replay():
    secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"

    assert make_totp_code(secret, at=59) == "287082"
    assert verify_totp(secret, "287082", at=59) == 1
    assert verify_totp(secret, "287082", at=59, last_counter=1) is None
    assert verify_totp(secret, "000000", at=59) is None


def test_encrypted_secret_round_trips_and_recovery_codes_are_hashed():
    key = Fernet.generate_key()
    secret = "JBSWY3DPEHPK3PXP"
    encrypted = encrypt_secret(secret, key)
    recovery_codes = generate_recovery_codes()

    assert decrypt_secret(encrypted, key) == secret
    assert len(recovery_codes) == 10
    assert len(set(recovery_codes)) == 10
    assert all(recovery_code_digest(code, b"test-pepper") != code for code in recovery_codes)
    assert recovery_code_digest(recovery_codes[0], b"test-pepper") == recovery_code_digest(
        recovery_codes[0].lower(), b"test-pepper"
    )