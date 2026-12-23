"""The same encryption as vault.py and push.py, from the `cryptography` package. Used only where Python keeps OpenSSL to itself:
the Python that docs/install.sh downloads on Mac and Linux. computer/crypto.txt pins the package."""
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import Prehashed
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


def gcm(key, nonce, data, tag=None):
    if tag is None:
        made = AESGCM(key).encrypt(nonce, data, None)
        return made[:-16], made[-16:]
    try:
        return AESGCM(key).decrypt(nonce, data + tag, None)
    except InvalidTag:
        return None


def public(secret):
    """The public half of a P-256 key, as browsers want it."""
    return ec.derive_private_key(secret, ec.SECP256R1()).public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def sign(secret, digest):
    return ec.derive_private_key(secret, ec.SECP256R1()).sign(digest, ec.ECDSA(Prehashed(hashes.SHA256())))
