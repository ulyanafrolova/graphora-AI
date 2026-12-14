"""String helpers for cache keys and URLs."""

import hashlib
import re


def hash_string(text):
    """A short, stable hash of a string, used as a cache key (not for passwords)."""
    return hashlib.sha1(text.encode()).hexdigest()[:12]


def slugify(text):
    """Lowercase words joined with dashes, for URLs."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
