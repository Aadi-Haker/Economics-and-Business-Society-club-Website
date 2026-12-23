import base64
import binascii
import hashlib
import hmac
import io
import secrets
import time
from urllib.parse import quote

from cryptography.fernet import Fernet
import qrcode


DEVELOPMENT_MFA_ENCRYPTION_KEY = Fernet.generate_key().decode("ascii")


def validate_encryption_key(key: str) -> None:
    Fernet(key.encode("ascii"))


def generate_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _totp_key(secret: str) -> bytes:
    normalized = secret.strip().replace(" ", "").upper()
    padding = "=" * ((8 - len(normalized) % 8) % 8)
    return base64.b32decode(normalized + padding, casefold=True)


def make_totp_code(secret: str, at: float | None = None) -> str:
    timestamp = time.time() if at is None else at
    counter = int(timestamp // 30)
    digest = hmac.new(_totp_key(secret), counter.to_bytes(8, "big"), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = int.from_bytes(digest[offset:offset + 4], "big") & 0x7FFFFFFF
    return f"{value % 1_000_000:06d}"


def verify_totp(
    secret: str,
    code: str,
    at: float | None = None,
    last_counter: int | None = None,
) -> int | None:
    if not isinstance(code, str) or len(code) != 6 or not code.isascii() or not code.isdigit():
        return None
    timestamp = time.time() if at is None else at
    current_counter = int(timestamp // 30)
    try:
        key = _totp_key(secret)
    except (ValueError, binascii.Error):
        return None
    for counter in range(max(0, current_counter - 1), current_counter + 2):
        if last_counter is not None and counter <= last_counter:
            continue
        digest = hmac.new(key, counter.to_bytes(8, "big"), hashlib.sha1).digest()
        offset = digest[-1] & 0x0F
        value = int.from_bytes(digest[offset:offset + 4], "big") & 0x7FFFFFFF
        expected = f"{value % 1_000_000:06d}"
        if hmac.compare_digest(code, expected):
            return counter
    return None


def encrypt_secret(secret: str, key: bytes | str) -> str:
    fernet_key = key.encode("ascii") if isinstance(key, str) else key
    return Fernet(fernet_key).encrypt(secret.encode("ascii")).decode("ascii")


def decrypt_secret(ciphertext: str, key: bytes | str) -> str:
    fernet_key = key.encode("ascii") if isinstance(key, str) else key
    return Fernet(fernet_key).decrypt(ciphertext.encode("ascii")).decode("ascii")


def provisioning_uri(secret: str, account: str, issuer: str = "CCRC EBS") -> str:
    label = quote(f"{issuer}:{account}", safe="")
    return (
        f"otpauth://totp/{label}?secret={quote(secret)}&issuer={quote(issuer)}"
        "&algorithm=SHA1&digits=6&period=30"
    )


def qr_code_data_uri(value: str) -> str:
    image = qrcode.make(value)
    output = io.BytesIO()
    image.save(output, format="PNG")
    encoded = base64.b64encode(output.getvalue()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def generate_recovery_codes() -> list[str]:
    return [secrets.token_hex(8).upper() for _ in range(10)]


def recovery_code_digest(code: str, pepper: bytes | str) -> str:
    key = pepper.encode("utf-8") if isinstance(pepper, str) else pepper
    normalized = "".join(character for character in code.upper() if character.isalnum())
    return hmac.new(key, normalized.encode("ascii", errors="ignore"), hashlib.sha256).hexdigest()