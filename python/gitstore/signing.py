import base64
import hashlib
import hmac
import time

from .errors import ConfigError, ValidationError


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _signature(secret: str, key: str, expires: int) -> str:
    payload = f"{key}:{expires}".encode()
    return _b64(hmac.new(secret.encode(), payload, hashlib.sha256).digest())


def sign_key(
    key: str,
    secret: str,
    ttl_seconds: int = 900,
    *,
    now: int | None = None,
) -> tuple[str, int]:
    if not secret:
        raise ConfigError("A signing secret is required to sign object keys")
    if ttl_seconds <= 0:
        raise ConfigError("ttl_seconds must be positive")
    expires = int(now if now is not None else time.time()) + ttl_seconds
    return _signature(secret, key, expires), expires


def signed_path(
    base_path: str,
    key: str,
    secret: str,
    ttl_seconds: int = 900,
    *,
    path: str | None = None,
) -> str:
    signature, expires = sign_key(key, secret, ttl_seconds)
    prefix = base_path.rstrip("/")
    tail = (path or key).lstrip("/")
    return f"{prefix}/{tail}?expires={expires}&signature={signature}"


def verify_key(
    key: str,
    secret: str,
    signature: str,
    expires: int | str,
    *,
    now: int | None = None,
) -> None:
    if not secret:
        raise ConfigError("A signing secret is required to verify object keys")
    try:
        expiry = int(expires)
    except (TypeError, ValueError) as exc:
        raise ValidationError("The link expiry is malformed") from exc

    current = int(now if now is not None else time.time())
    if expiry < current:
        raise ValidationError("This link has expired")

    expected = _signature(secret, key, expiry)
    if not hmac.compare_digest(expected, signature or ""):
        raise ValidationError("This link signature is not valid")
