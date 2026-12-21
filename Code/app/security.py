"""Passwords, login throttling and form tokens. Standard library only."""
import hashlib
import hmac
import secrets
import threading
import time
from pathlib import Path

N, R, P = 2**14, 8, 5  # about 16 MB of memory, five passes; stored in each hash, so it can be raised later
MIN_PASSWORD = 10


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode(), salt=salt, n=N, r=R, p=P)
    return f"scrypt${N}${R}${P}${salt.hex()}${key.hex()}"


def check_password(password: str, stored: str) -> bool:
    _, n, r, p, salt, key = stored.split("$")
    got = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p))
    return hmac.compare_digest(got.hex(), key)


# Checked when the username is unknown, so both cases take the same time.
DUMMY_HASH = hash_password(secrets.token_hex(16))


def load_secret(data_dir: Path) -> str:
    """The cookie-signing key is created on first start and never leaves the server."""
    path = data_dir / "secret.key"
    if not path.exists():
        path.touch(mode=0o600)
        path.write_text(secrets.token_hex(32))
    return path.read_text().strip()


class LoginThrottle:
    """Five attempts per username and computer, then a pause of five minutes.

    Counting per computer means that a stranger cannot lock a colleague out. A second limit
    per computer stops guessing across many usernames. An attempt is counted before the
    password is checked, so parallel guesses do not slip through.
    """

    def __init__(self, limit=5, per_computer=40, window=300):
        self.limit, self.per_computer, self.window = limit, per_computer, window
        self.attempts, self.lock = {}, threading.Lock()

    def allow(self, name, computer) -> bool:
        now = time.monotonic()
        with self.lock:
            self.attempts = {k: kept for k, times in self.attempts.items()
                             if (kept := [t for t in times if t > now - self.window])}
            keys = [((name.lower(), computer), self.limit), (("", computer), self.per_computer)]
            if any(len(self.attempts.get(k, [])) >= limit for k, limit in keys):
                return False
            for key, _ in keys:
                self.attempts.setdefault(key, []).append(now)
            return True

    def clear(self, name, computer):
        with self.lock:
            self.attempts.pop((name.lower(), computer), None)
