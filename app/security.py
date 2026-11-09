"""Passwords and log-in sessions (R5).

Passwords are stored only as salted PBKDF2-SHA256 hashes (Python's standard library, 200,000
rounds), so a stolen database does not reveal them. A log-in returns a random token that
expires after 8 hours (one clinical shift).
"""
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

ROUNDS = 200_000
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
