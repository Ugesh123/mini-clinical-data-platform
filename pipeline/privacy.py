"""Pseudonyms and date shifting. The secret key never goes into any output."""
import hashlib, hmac, os, secrets
from datetime import date, timedelta
from pathlib import Path


def load_key(path=".secret_key"):
    """Use PSEUDONYM_KEY if set, else a local key file (created once, git-ignored)."""
    env = os.environ.get("PSEUDONYM_KEY")
    if env:
        return env.encode()
    p = Path(path)
    if not p.exists():
        p.write_text(secrets.token_hex(32))
        p.chmod(0o600)
    return p.read_text().strip().encode()


def _digest(key, text):
    return hmac.new(key, text.encode(), hashlib.sha256).hexdigest()


def pseudonym(key, patient_id):
    return "P" + _digest(key, "id:" + patient_id)[:16]


def adult_from(birth):
    """The 18th birthday. A 29 February birthday counts from 1 March."""
    try:
        return birth.replace(year=birth.year + 18)
    except ValueError:
        return date(birth.year + 18, 3, 1)


def shift_days(key, patient_id, birth):
    """One offset per patient, 30 to 1461 days (about one leap cycle).

    Leap years mean a plain day shift can move the 18th birthday by one day.
    We only accept an offset that keeps it exactly in place, so age 18+ never changes.
    """
    # Normally shift into the past. A few very old birth dates (around 1902, next to the
    # skipped leap year 1900) have no safe past offset, so they shift forward instead.
    for sign in (-1, 1):
        for attempt in range(1000):
            n = sign * (int(_digest(key, f"shift:{patient_id}:{attempt}"), 16) % 1432 + 30)
            if adult_from(birth + timedelta(days=n)) == adult_from(birth) + timedelta(days=n):
                return n
    raise RuntimeError("no safe date shift found")
