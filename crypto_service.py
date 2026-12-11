"""Stateless helpers for synthetic research/tests only. Clinical keys live in browser Web Crypto.

app.py deliberately does not import this module or accept clinical plaintext/keys.
"""
import base64
import json
import os

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def derive(secret, context):
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=b"CryptHealth/HKDF/v1", info=context.encode()).derive(secret)


def seal(key, plaintext, context):
    nonce = os.urandom(12)
    return base64.b64encode(nonce + AESGCM(key).encrypt(nonce, plaintext, context)).decode()


def open_seal(key, envelope, context):
    packed = base64.b64decode(envelope, validate=True)
    return AESGCM(key).decrypt(packed[:12], packed[12:], context)
