import time

import pytest

from gitstore import ValidationError, sign_key, signed_path, verify_key

SECRET = "a-long-random-secret-value"


def test_sign_and_verify_round_trip():
    signature, expires = sign_key("media/kyc/a.pdf", SECRET, ttl_seconds=60)
    verify_key("media/kyc/a.pdf", SECRET, signature, expires)


def test_expired_link_is_rejected():
    past = int(time.time()) - 120
    signature, expires = sign_key("media/kyc/a.pdf", SECRET, ttl_seconds=1, now=past)
    with pytest.raises(ValidationError):
        verify_key("media/kyc/a.pdf", SECRET, signature, expires)


def test_signature_is_bound_to_the_key():
    signature, expires = sign_key("media/kyc/a.pdf", SECRET, ttl_seconds=60)
    with pytest.raises(ValidationError):
        verify_key("media/kyc/b.pdf", SECRET, signature, expires)


def test_tampered_signature_is_rejected():
    _, expires = sign_key("media/kyc/a.pdf", SECRET, ttl_seconds=60)
    with pytest.raises(ValidationError):
        verify_key("media/kyc/a.pdf", SECRET, "forged", expires)


def test_signed_path_contains_query_parameters():
    path = signed_path("/media", "media/kyc/a.pdf", SECRET, ttl_seconds=60)
    assert path.startswith("/media/media/kyc/a.pdf?expires=")
    assert "signature=" in path
