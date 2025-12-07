# signature_carver.py (L0 & L1 Extraction Only)
# --------------------------------------------
# This file performs:
#   L0 – Header/Footer Based Extraction
#   L1 – Simple Contiguous Extraction (no fragmentation logic)

import os
import re
import uuid
import struct
import mmap
import json
from datetime import datetime

# ------------------- Configuration -------------------
DEFAULT_BLOCK_SIZE = 64 * 1024
MAX_EXTRACT_SIZE = 50 * 1024 * 1024
MIN_AUDIO_BYTES = 256

FILE_SIGNATURES = {
    "mp3": {"hdr": b"ID3", "type": "stream"},
    "wav": {"hdr": b"RIFF", "foot": b"WAVE", "type": "container"},
    "au":  {"hdr": b".snd", "type": "container"},
    "wma": {"hdr": b"\x30\x26\xb2\x75\x8e\x66\xcf\x11", "type": "asf"},
}

# ------------------- Validators -------------------
def is_probable_mp3(data):
    if not data:
        return False
    if data.startswith(b"ID3"):
        return True
    scan = data[:64*1024]
    syncs = 0
    i = 0
    while i < len(scan) - 1 and syncs < 2:
        if scan[i] == 0xFF and (scan[i+1] & 0xE0) == 0xE0:
            syncs += 1
            i += 2
        else:
            i += 1
    return syncs >= 2

def is_probable_wav(data):
    return len(data) >= 12 and data.startswith(b"RIFF") and data[8:12] == b"WAVE"

def is_probable_au(data):
    return data.startswith(b".snd") and len(data) > 24

def is_probable_wma(data):
    sig = b"\x30\x26\xb2\x75\x8e\x66\xcf\x11"
    return data.startswith(sig) and len(data) > 32

VALIDATORS = {
    "mp3": is_probable_mp3,
    "wav": is_probable_wav,
    "au": is_probable_au,
    "wma": is_probable_wma,
}

# ------------------- Utility -------------------
def _write(path, data):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return path

# Fix WAV/ASF sizes

def fix_riff_size(bs):
    if not bs.startswith(b"RIFF") or len(bs) < 12:
        return bs
    total = len(bs) - 8
    try:
        return bs[:4] + struct.pack("<I", total) + bs[8:]
    except:
        return bs

def fix_asf_size(bs):
    sig = b"\x30\x26\xb2\x75\x8e\x66\xcf\x11"
    if not bs.startswith(sig) or len(bs) < 24:
        return bs
    try:
        return bs[:16] + struct.pack("<Q", len(bs)) + bs[24:]
    except:
        return bs

# ------------------- Main Class: L0 + L1 -------------------
class SignatureCarver:
    def __init__(self, image_path, output_dir, debug=False):
        self.image_path = image_path
        self.output_dir = output_dir
        self.debug = debug
        os.makedirs(self.output_dir, exist_ok=True)

    def _load(self):
        f = open(self.image_path, "rb")
        try:
            mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
            return f, mm
        except:
            f.seek(0)
            data = f.read()
            f.close()
            return None, data

    # ---------------- L0: contiguous extraction ----------------
    def extract_L0(self, data):
        saved = []
        for fmt, sig in FILE_SIGNATURES.items():
            hdr = sig["hdr"]
            foot = sig.get("foot")
            pos = 0
            
            while True:
                pos = data.find(hdr, pos)
                if pos == -1:
                    break

                if foot:
                    foot_rel = data.find(foot, pos + len(hdr))
                    if foot_rel != -1:
                        end = pos + foot_rel + len(foot)
                    else:
                        end = min(pos + MAX_EXTRACT_SIZE, len(data))
                else:
                    end = min(pos + MAX_EXTRACT_SIZE, len(data))

                fragment = data[pos:end]
                if len(fragment) >= MIN_AUDIO_BYTES and VALIDATORS[fmt](fragment[:8192]):
                    if fmt == "wav": fragment = fix_riff_size(fragment)
                    if fmt == "wma": fragment = fix_asf_size(fragment)

                    filename = f"{os.path.basename(self.image_path)}_{fmt}_L0_{pos}.{fmt}"
                    full_path = os.path.join(self.output_dir, filename)
                    _write(full_path, fragment)
                    saved.append(full_path)

                pos = end
        return saved

    # ---------------- L1: simple contiguous scan ----------------
    def extract_L1(self, data):
        # L1 = same as L0 but without footer logic
        saved = []
        for fmt, sig in FILE_SIGNATURES.items():
            hdr = sig["hdr"]
            for m in re.finditer(re.escape(hdr), data):
                start = m.start()
                end = min(start + MAX_EXTRACT_SIZE, len(data))
                fragment = data[start:end]
                if fmt == "wav": fragment = fix_riff_size(fragment)
                if fmt == "wma": fragment = fix_asf_size(fragment)

                filename = f"{os.path.basename(self.image_path)}_{fmt}_L1_{start}.{fmt}"
                full_path = os.path.join(self.output_dir, filename)
                _write(full_path, fragment)
                saved.append(full_path)
        return saved

    # ---------------- Runner ----------------
    def run(self):
        fh, data = self._load()
        try:
            all_saved = []
            all_saved.extend(self.extract_L0(data))
            all_saved.extend(self.extract_L1(data))
            return all_saved
        finally:
            if isinstance(data, mmap.mmap): data.close()
            if fh: fh.close()
