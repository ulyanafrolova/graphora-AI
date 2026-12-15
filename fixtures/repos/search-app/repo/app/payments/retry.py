"""Retries with exponential backoff for calls that may fail for a while."""

import time


def backoff_delays(attempts, base=0.5):
    """Delays between attempts: base, 2 * base, 4 * base, ..."""
    return [base * 2**n for n in range(attempts - 1)]


def with_retry(call, attempts):
    """Run call; when it raises, wait and try again, up to attempts times in total."""
    delays = backoff_delays(attempts)
    for delay in delays:
        try:
            return call()
        except Exception:
            time.sleep(delay)
    return call()
