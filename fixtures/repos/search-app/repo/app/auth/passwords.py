"""Password hashing with a random salt (PBKDF2)."""

import hashlib
import hmac
import os

ITERATIONS = 200_000


def hash_password(password):
    """Return salt and hash of a password; the plain password is never stored."""
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return salt.hex() + ":" + digest.hex()


def verify_password(password, stored):
    """Check a password against a stored salt and hash in constant time."""
    salt_hex, digest_hex = stored.split(":")
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), ITERATIONS)
    return hmac.compare_digest(digest.hex(), digest_hex)
