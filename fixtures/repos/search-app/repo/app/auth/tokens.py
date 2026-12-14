"""Signed login tokens with an expiry time."""

import hashlib
import hmac
import time

LIFETIME_SECONDS = 3600


def issue_token(user_id, secret):
    """Create a token for a user that expires after LIFETIME_SECONDS."""
    expires = int(time.time()) + LIFETIME_SECONDS
    payload = f"{user_id}.{expires}"
    signature = hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
    return payload + "." + signature


class TokenValidator:
    """Checks the signature and the expiry of a login token."""

    def __init__(self, secret):
        self.secret = secret

    def validate(self, token):
        user_id, expires, signature = token.split(".")
        payload = f"{user_id}.{expires}"
        expected = hmac.new(self.secret.encode(), payload.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, signature) or self.is_expired(int(expires)):
            return None
        return user_id

    def is_expired(self, expires):
        return expires < time.time()
