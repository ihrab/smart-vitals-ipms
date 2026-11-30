"""Passwords and log-in sessions (R5).

Passwords are stored only as salted PBKDF2-SHA256 hashes (Python's standard library, 600,000
rounds: OWASP's minimum for PBKDF2-HMAC-SHA256), so a stolen database does not reveal them. A log-in returns a random token that
expires after 8 hours (one clinical shift).
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

ROUNDS = 600_000          # older hashes keep their own round count (it is stored in the hash)
SESSION_HOURS = 8


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ROUNDS).hex()
    return f"pbkdf2_sha256${ROUNDS}${salt}${digest}"


def check_password(password, stored):
    _, rounds, salt, digest = stored.split("$")
    test = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(rounds)).hex()
    return hmac.compare_digest(test, digest)          # constant time: no timing hints


def new_session():
    token = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + timedelta(hours=SESSION_HOURS)
    return token, expires.isoformat()


def device_key(master, patient_id):
    """The key of ONE patient's phone (or ward gateway), derived from the provisioning secret. A phone's key is
    valid only for its own patient: a lost or copied phone cannot send readings for anyone else (least privilege)."""
    return hmac.new(master.encode(), f"smart-vitals device {patient_id}".encode(), hashlib.sha256).hexdigest()
