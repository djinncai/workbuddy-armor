#!/usr/bin/env python3
"""Minimal Electron app.asar reader / repacker (offset-preserving rebuild).

Layout (verified against WorkBuddy 5.13.1 app.asar):
  [u32 4][u32 headerBufLen][u32 payloadLen][u32 jsonLen][json bytes][pad to 4] [file data...]
Data base = 16 + align4(jsonLen); entry offsets are relative to that base.
"""
import json
import os
import struct


def align4(x: int) -> int:
    return (x + 3) // 4 * 4


def _lookup(header: dict, path: str) -> dict:
    node = header
    for part in path.split("/"):
        node = node["files"][part]
    return node


class Asar:
    def __init__(self, path: str):
        self.path = path
        with open(path, "rb") as f:
            head = f.read(16)
            if len(head) != 16:
                raise ValueError("short asar header")
            self.json_len = struct.unpack("<I", head[12:16])[0]
            raw = f.read(self.json_len)
        self.header = json.loads(raw.decode("utf-8"))
        self.base = 16 + align4(self.json_len)

    def read(self, path: str) -> bytes:
        e = _lookup(self.header, path)
        if "offset" not in e:
            raise ValueError(f"{path} is unpacked")
        with open(self.path, "rb") as f:
            f.seek(self.base + int(e["offset"]))
            return f.read(int(e["size"]))

    def walk(self):
        out = []

        def rec(node, prefix):
            for k, v in node.items():
                p = prefix + k
                if "files" in v:
                    rec(v["files"], p + "/")
                else:
                    out.append((p, v))

        rec(self.header["files"], "")
        return out


def pack(orig: Asar, replacements: dict, integrity: dict, out_path: str) -> dict:
    """Write a new asar: replacements maps entry path -> new bytes (packed files only).
    integrity maps entry path -> new integrity dict (for unpacked files)."""
    header = json.loads(json.dumps(orig.header))
    entries = orig.walk()
    # map original data by path (read lazily in order)
    chunks = []
    offset = 0
    for p, _ in entries:
        node = _lookup(header, p)
        if "offset" in node:
            data = replacements[p] if p in replacements else orig.read(p)
            node["offset"] = str(offset)
            node["size"] = len(data)
            chunks.append(data)
            offset += len(data)
        else:
            if p in replacements:
                raise ValueError(f"cannot inline-replace unpacked entry {p}")
    for p, integ in (integrity or {}).items():
        _lookup(header, p)["integrity"] = integ

    js = json.dumps(header, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    n = len(js)
    pad = align4(n) - n
    header_buf_len = 8 + align4(n)
    size_pickle = struct.pack("<II", 4, header_buf_len)
    hdr_pickle = struct.pack("<II", 4 + align4(n), n) + js + b"\x00" * pad
    with open(out_path, "wb") as f:
        f.write(size_pickle)
        f.write(hdr_pickle)
        for c in chunks:
            f.write(c)
    return {"json_len": n, "base": 16 + align4(n), "data_bytes": offset}


def sha256_block_integrity(data: bytes, block_size: int = 4194304) -> dict:
    import hashlib

    h = hashlib.sha256()
    h.update(data)
    blocks = []
    for i in range(0, len(data), block_size):
        blocks.append(hashlib.sha256(data[i : i + block_size]).hexdigest())
    return {
        "algorithm": "SHA256",
        "hash": h.hexdigest(),
        "blockSize": block_size,
        "blocks": blocks,
    }
