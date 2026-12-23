"""Encrypted files, read and written in pieces: never whole in memory, never open on the disk.

A box has its own random key, kept sealed in the database. Pieces carry their position, so none can be moved, cut off or swapped.
"""
import io
import os
import struct

import vault

PIECE = 256 * 1024
TAG = 16


def nonce(part, index, last):
    return struct.pack(">III", part, index, last)  # `part`: the number of the file, so that files with the same key never repeat one


class Writer:
    def __init__(self, path, key, part):
        self.key, self.part, self.index, self.waiting = key, part, 0, b""
        self.file = os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0), 0o600), "wb")

    def _put(self, piece, last):
        data, tag = vault.gcm(self.key, nonce(self.part, self.index, last), piece)
        self.file.write(tag + data)
        self.index += 1

    def write(self, data):
        self.waiting += data
        while len(self.waiting) > PIECE:  # the last piece is only known at the end
            self._put(self.waiting[:PIECE], 0)
            self.waiting = self.waiting[PIECE:]

    def __enter__(self):
        return self

    def __exit__(self, kind, *_):
        if not kind:
            self._put(self.waiting, 1)
        self.file.close()


class Reader(io.RawIOBase):
    """Works like an open file, so zipfile and the PDF reader can jump inside it."""

    def __init__(self, path, key, part):
        super().__init__()
        self.file, self.key, self.part = open(path, "rb"), key, part
        whole = os.fstat(self.file.fileno()).st_size
        self.pieces = -(-whole // (PIECE + TAG))
        self.size, self.at, self.index, self.piece = whole - self.pieces * TAG, 0, None, b""

    def readable(self):
        return True

    def seekable(self):
        return True

    def seek(self, to, whence=0):
        self.at = max(0, to + (0, self.at, self.size)[whence])
        return self.at

    def readinto(self, into):
        if self.at >= self.size:
            return 0
        index, start = divmod(self.at, PIECE)
        if index != self.index:
            self.file.seek(index * (PIECE + TAG))
            raw = self.file.read(PIECE + TAG)
            piece = vault.gcm(self.key, nonce(self.part, index, int(index == self.pieces - 1)), raw[TAG:], raw[:TAG]) if len(raw) >= TAG else None
            if piece is None:
                raise OSError("this file is damaged")
            self.index, self.piece = index, piece
        n = min(len(into), len(self.piece) - start)
        into[:n] = self.piece[start:start + n]
        self.at += n
        return n

    def close(self):
        self.file.close()
        super().close()


def opened(path, key, part):
    return io.BufferedReader(Reader(path, key, part), 65536)
