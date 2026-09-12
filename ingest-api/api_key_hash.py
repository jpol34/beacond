"""Shared API-key hashing -- used by both main.py (auth resolution) and
manage_keys.py (key creation/import), so the two can never drift apart on
how a presented key maps to a stored key_hash."""
import hashlib


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()
