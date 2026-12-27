"""Seals the members' records (user_store.py), so the files on the disk, in a
backup or on a copy of either can't be read. The key is a setting, DATA_KEY,
and isn't stored with them. Without it every member's songs are lost for good.

The admin's records and the archive aren't sealed.
"""

import os
import secrets
from functools import lru_cache
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

# The first byte of everything sealed, so another way of sealing can be told
# from this one if there ever is one.
_VERSION = b"\x01"
_NONCE = 12


def _main_key() -> bytes | None:
    value = os.environ.get("DATA_KEY", "").strip()
    if not value:
        return None
    try:
        key = bytes.fromhex(value)
    except ValueError:
        key = b""
    if len(key) != 32:
        raise RuntimeError(
            "DATA_KEY must be 64 hexadecimal characters. Make one with: "
            'python3 -c "import secrets; print(secrets.token_hex(32))"'
        )
    return key


_KEY = _main_key()


def has_key() -> bool:
    return _KEY is not None


class Damaged(Exception):
    """What's there can't be opened: it was changed, moved from somewhere
    else, or sealed with another key."""


@lru_cache(maxsize=512)
def derive(purpose: str) -> bytes:
    """A key for one purpose only, made from the main one."""
    if _KEY is None:
        raise RuntimeError("DATA_KEY isn't set.")
    return HKDF(algorithm=SHA256(), length=32, salt=None, info=purpose.encode()).derive(_KEY)


def seal(account_id: str, name: str, data: bytes) -> bytes:
    """`data` sealed as the account's record `name`. Every account has a key
    of its own, and whose it is and its name are sealed in: a file that is
    moved to another account or another name doesn't open there."""
    nonce = secrets.token_bytes(_NONCE)
    box = AESGCM(derive(f"account {account_id}"))
    return _VERSION + nonce + box.encrypt(nonce, data, f"{account_id}/{name}".encode())


def unseal(account_id: str, name: str, sealed: bytes) -> bytes:
    if sealed[:1] != _VERSION:
        raise Damaged(name)
    nonce, rest = sealed[1:1 + _NONCE], sealed[1 + _NONCE:]
    box = AESGCM(derive(f"account {account_id}"))
    try:
        return box.decrypt(nonce, rest, f"{account_id}/{name}".encode())
    except (InvalidTag, ValueError):
        raise Damaged(name) from None


def check_key(path: Path) -> None:
    """Stops the app from starting with another key than the one the records
    there are sealed with (a typing mistake in the settings): what was saved
    with that would be lost once it's corrected. `path` is a small file
    sealed with the right one, made the first time."""
    from data_store import write_bytes  # not needed by anything else here

    if not path.exists():
        write_bytes(path, seal("check", "key", b"ok"))
    try:
        unseal("check", "key", path.read_bytes())
    except Damaged:
        raise RuntimeError(
            f"DATA_KEY isn't the key the accounts are sealed with ({path.name} doesn't open). "
            "Put the right one back."
        ) from None
