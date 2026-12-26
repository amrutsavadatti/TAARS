"""Password hashing with scrypt, which is slow and memory-hungry on purpose."""

import hashlib
import hmac
import secrets

# About 16 MB and a few tens of milliseconds for each guess.
N, R, P = 2**14, 8, 1
MIN_LENGTH = 10
MAX_LENGTH = 200


def _scrypt(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=n, r=r, p=p)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"scrypt${N}${R}${P}${salt.hex()}${_scrypt(password, salt, N, R, P).hex()}"


def verify_password(password: str, stored: str) -> bool:
    _, n, r, p, salt, expected = stored.split("$")
    actual = _scrypt(password, bytes.fromhex(salt), int(n), int(r), int(p))
    return hmac.compare_digest(actual, bytes.fromhex(expected))
