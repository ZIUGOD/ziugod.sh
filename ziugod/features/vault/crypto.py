"""The cryptography behind private notes.

AES-256-GCM encrypts, and refuses anything altered. Every ciphertext is tied to
a context (whose it is and what for), so it cannot be moved somewhere else.

A "lock" holds a user's notes key, encrypted with a key that scrypt derives
from a secret: their password, or their recovery code. It carries its own salt
and cost, so the cost in core/config.py can be raised later.
"""

import base64
import hashlib
import os
import re
import struct

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from django.views.decorators.debug import sensitive_variables

from core import config

KEY_BYTES = 32
NONCE_BYTES = 12
SALT_BYTES = 16
TAG_BYTES = 16
VERSION = 1
SCRYPT_R = 8
RECOVERY_BYTES = 20  # 160 bits: 32 characters

# version, log2 of scrypt's n, r, p
_HEADER = struct.Struct(">BBBB")


class Unreadable(Exception):
    """Wrong key, wrong context, or altered data."""


def new_key() -> bytes:
    return os.urandom(KEY_BYTES)


@sensitive_variables()
def encrypt(key: bytes, data: bytes, context: str) -> bytes:
    nonce = os.urandom(NONCE_BYTES)
    sealed = AESGCM(key).encrypt(nonce, data, context.encode())
    return bytes([VERSION]) + nonce + sealed


@sensitive_variables()
def decrypt(key: bytes, blob: bytes, context: str) -> bytes:
    blob = bytes(blob)
    if len(blob) < 1 + NONCE_BYTES + TAG_BYTES or blob[0] != VERSION:
        raise Unreadable("Not something this version encrypted.")
    nonce, sealed = blob[1 : 1 + NONCE_BYTES], blob[1 + NONCE_BYTES :]
    try:
        return AESGCM(key).decrypt(nonce, sealed, context.encode())
    except InvalidTag:
        raise Unreadable("Wrong key, or the data was altered.") from None


@sensitive_variables()
def _stretch(secret: str, salt: bytes, log2_n: int, r: int, p: int) -> bytes:
    n = 1 << log2_n
    return hashlib.scrypt(
        secret.encode(),
        salt=salt,
        n=n,
        r=r,
        p=p,
        maxmem=128 * r * (n + p + 2) + 1024,
        dklen=KEY_BYTES,
    )


@sensitive_variables()
def make_lock(secret: str, key: bytes, context: str) -> bytes:
    log2_n, p = config.NOTES_KDF_LOG2_N, config.NOTES_KDF_P
    salt = os.urandom(SALT_BYTES)
    wrapping = _stretch(secret, salt, log2_n, SCRYPT_R, p)
    header = _HEADER.pack(VERSION, log2_n, SCRYPT_R, p)
    return header + salt + encrypt(wrapping, key, context)


@sensitive_variables()
def open_lock(secret: str, lock: bytes, context: str) -> bytes | None:
    """The key inside the lock, or None if `secret` does not open it."""
    lock = bytes(lock)
    start = _HEADER.size + SALT_BYTES
    if len(lock) <= start:
        return None
    version, log2_n, r, p = _HEADER.unpack_from(lock)
    if version != VERSION:
        return None
    wrapping = _stretch(secret, lock[_HEADER.size : start], log2_n, r, p)
    try:
        return decrypt(wrapping, lock[start:], context)
    except Unreadable:
        return None


def new_recovery_code() -> str:
    text = base64.b32encode(os.urandom(RECOVERY_BYTES)).decode()
    return "-".join(text[i : i + 4] for i in range(0, len(text), 4))


def normalize_code(code: str) -> str:
    """A recovery code as typed: any case, spaces or dashes. The alphabet has
    no 0, 1 or 8, so those can only be a misread O, I or B."""
    plain = re.sub(r"[^A-Z0-9]", "", code.upper())
    return plain.translate(str.maketrans("018", "OIB"))


@sensitive_variables()
def derive_cookie_key(secret_key: str, salt: bytes) -> bytes:
    """The key of one session's cookie: needs the server's SECRET_KEY and the
    random value kept in that session."""
    return HKDF(
        algorithm=hashes.SHA256(),
        length=KEY_BYTES,
        salt=salt,
        info=b"ziugod.vault.cookie",
    ).derive(secret_key.encode())
