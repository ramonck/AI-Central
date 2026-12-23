"""Encryption of private text: AES-256-GCM from the OpenSSL library that Python itself uses, called through ctypes.

`seal` turns text into bytes, `unseal` turns them back. In the database, bytes always means sealed text.
"""
import ctypes
import ctypes.util
import os
import secrets
import sys
from pathlib import Path

MAGIC = b"SK1"
DAMAGED = "[unreadable: damaged, or sealed with another key]"
_key = None
_crypto = None


class VaultError(Exception):
    """Encryption is not possible. Never store text in the open instead."""


def key_path():
    """systemd hands the key over in CREDENTIALS_DIRECTORY, so the service cannot change it."""
    given = os.environ.get("CREDENTIALS_DIRECTORY")
    if given and (Path(given) / "history.key").exists():
        return Path(given) / "history.key"
    return Path(os.environ.get("SKYNET_KEY", Path(__file__).resolve().parent / "history.key"))


def load(create=False):
    global _key
    path = key_path()
    if create and not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(secrets.token_hex(32) + "\n")
    try:
        key = bytes.fromhex(path.read_text("ascii").strip())
    except (OSError, ValueError):
        raise VaultError(f"The history key cannot be read: {path}. Restore it from your copy.")
    if len(key) != 32:
        raise VaultError(f"The history key is not valid: {path}. Restore it from your copy.")
    _key = key


def library():
    """The OpenSSL already loaded by Python's ssl module, wherever the system keeps it. None if there is no way to reach it."""
    global _crypto
    if _crypto is not None:
        return _crypto or None
    import _ssl
    own = getattr(_ssl, "__file__", None)
    names = [own, *(str(f) for f in Path(sys.base_prefix, "DLLs").glob("libcrypto*.dll")), "libcrypto.so.3", "libcrypto.so.1.1"]
    if sys.platform != "darwin":  # macOS aborts the program when its own copy is opened by name
        names.append(ctypes.util.find_library("crypto"))
    for name in filter(None, names):
        try:
            lib = ctypes.CDLL(name)
            p, i, n = ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(ctypes.c_int)
            for f, result, args in (
                    ("EVP_CIPHER_CTX_new", p, []), ("EVP_CIPHER_CTX_free", None, [p]), ("EVP_aes_256_gcm", p, []),
                    ("EVP_CIPHER_CTX_ctrl", i, [p, i, i, p]),
                    ("EVP_CipherInit_ex", i, [p, p, p, ctypes.c_char_p, ctypes.c_char_p, i]),
                    ("EVP_CipherUpdate", i, [p, p, n, ctypes.c_char_p, i]), ("EVP_CipherFinal_ex", i, [p, p, n])):
                getattr(lib, f).restype, getattr(lib, f).argtypes = result, args
        except (OSError, AttributeError):
            continue
        _crypto = lib
        return lib
    _crypto = False
    return None


def package():
    """The other way, for a Python that keeps OpenSSL to itself."""
    try:
        import sealing
        return sealing
    except ImportError:
        raise VaultError("OpenSSL was not found, so the history cannot be encrypted. Install Python with ssl support.") from None


def gcm(key, nonce, data, tag=None):
    """Encrypts and returns (text, tag). With a tag it decrypts, and returns None if anything was changed."""
    lib = library()
    if not lib:
        return package().gcm(key, nonce, data, tag)
    ctx, out, n = lib.EVP_CIPHER_CTX_new(), ctypes.create_string_buffer(len(data) + 16), ctypes.c_int()
    if not ctx:
        raise VaultError("OpenSSL failed.")
    try:
        ok = lib.EVP_CipherInit_ex(ctx, lib.EVP_aes_256_gcm(), None, key, nonce, int(tag is None)) == 1  # default nonce: 12 bytes
        ok = ok and lib.EVP_CipherUpdate(ctx, out, ctypes.byref(n), data, len(data)) == 1
        size = n.value
        if tag is not None:
            ok = ok and lib.EVP_CIPHER_CTX_ctrl(ctx, 0x11, 16, ctypes.create_string_buffer(tag, 16)) == 1  # set the expected tag
            return out.raw[:size] if ok and lib.EVP_CipherFinal_ex(ctx, ctypes.byref(out, size), ctypes.byref(n)) == 1 else None
        made = ctypes.create_string_buffer(16)
        ok = ok and lib.EVP_CipherFinal_ex(ctx, ctypes.byref(out, size), ctypes.byref(n)) == 1
        if not (ok and lib.EVP_CIPHER_CTX_ctrl(ctx, 0x10, 16, made) == 1):  # read the tag
            raise VaultError("OpenSSL failed.")
        return out.raw[:size], made.raw
    finally:
        lib.EVP_CIPHER_CTX_free(ctx)


def seal(text):
    """Empty, missing and already sealed values pass through."""
    if not isinstance(text, str) or not text:
        return text
    if _key is None:
        load()
    nonce = secrets.token_bytes(12)
    data, tag = gcm(_key, nonce, text.encode("utf-8", "surrogatepass"))
    return MAGIC + nonce + tag + data


def unseal(blob):
    if _key is None:
        load()
    data = gcm(_key, blob[3:15], blob[31:], blob[15:31]) if blob[:3] == MAGIC and len(blob) > 31 else None
    return DAMAGED if data is None else data.decode("utf-8", "surrogatepass")
