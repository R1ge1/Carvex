import os
import re
import mmap
import struct
import json
from datetime import datetime
from collections import defaultdict
from typing import List, Dict

DEFAULT_BLOCK_SIZE = 64 * 1024
MAX_EXTRACT_SIZE = 50 * 1024 * 1024
MIN_AUDIO_BYTES = 256
MAX_GAP_BLOCKS = 3
RECURSIVE_DEPTH = 2

FILE_SIGNATURES = {
    "mp3": {"hdr": b"ID3"},
    "wav": {"hdr": b"RIFF", "foot": b"WAVE"},
    "au":  {"hdr": b".snd"},
    "wma": {"hdr": b"\x30\x26\xb2\x75\x8e\x66\xcf\x11"},
}

# ---------------- Validators ----------------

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

# ---------------- File Fixers ----------------

def fix_riff_size(bs):
    if not bs.startswith(b"RIFF") or len(bs) < 12:
        return bs
    total = len(bs) - 8
    return bs[:4] + struct.pack("<I", total) + bs[8:]

def fix_asf_size(bs):
    sig = b"\x30\x26\xb2\x75\x8e\x66\xcf\x11"
    if not bs.startswith(sig) or len(bs) < 24:
        return bs
    return bs[:16] + struct.pack("<Q", len(bs)) + bs[24:]

# ---------------- Core Fragmented Carver ----------------

class FragmentedCarver:
    def __init__(self, image_path, output_dir, block_size=DEFAULT_BLOCK_SIZE, debug=False):
        self.image_path = image_path
        self.output_dir = output_dir
        self.block_size = block_size
        self.debug = debug
        os.makedirs(self.output_dir, exist_ok=True)

    def _load(self):
        try:
            f = open(self.image_path, "rb")
            mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
            return f, mm
        except:
            if 'f' in locals(): f.close()
            with open(self.image_path, "rb") as f:
                data = f.read()
            return None, data

    def identify_blocks(self, data):
        blocks = defaultdict(list)
        size = len(data)

        for off in range(0, size, self.block_size):
            block = data[off: off + self.block_size]
            for fmt, sig in FILE_SIGNATURES.items():
                if sig["hdr"] in block:
                    blocks[fmt].append(off)
        return blocks

    def chain_blocks(self, offsets):
        if not offsets:
            return []
        offsets = sorted(offsets)
        chains = []
        cur = [offsets[0]]

        for o in offsets[1:]:
            if (o - cur[-1]) <= (self.block_size * MAX_GAP_BLOCKS):
                cur.append(o)
            else:
                chains.append(cur)
                cur = [o]
        chains.append(cur)
        return chains

    def reassemble_chain(self, chain, data):
        if not chain:
            return b""
        start = chain[0]
        end = chain[-1] + self.block_size
        out = bytearray()

        for off in range(start, end, self.block_size):
            if off in chain:
                out.extend(data[off: off + self.block_size])
            else:
                out.extend(b"\x00" * self.block_size)
        return bytes(out[:MAX_EXTRACT_SIZE])

    def nested_extract(self, data, label, depth=0):
        if depth >= RECURSIVE_DEPTH:
            return []
        saved = []

        for fmt, sig in FILE_SIGNATURES.items():
            hdr = sig["hdr"]
            for m in re.finditer(re.escape(hdr), data):
                start = m.start()
                fragment = data[start: start + MAX_EXTRACT_SIZE]
                if len(fragment) < MIN_AUDIO_BYTES:
                    continue

                validator = VALIDATORS.get(fmt)
                if not validator(fragment[:8192]):
                    continue

                if fmt == "wav": fragment = fix_riff_size(fragment)
                if fmt == "wma": fragment = fix_asf_size(fragment)

                fname = f"{label}_nested_{fmt}_{start}.{fmt}"
                full = os.path.join(self.output_dir, fname)
                with open(full, "wb") as f:
                    f.write(fragment)
                saved.append(full)

                saved.extend(self.nested_extract(fragment, fname, depth+1))
        return saved

    def detect_overlaps(self, chains):
        overlaps = []
        for i in range(len(chains)):
            fmt_a, chain_a = chains[i]
            for j in range(i+1, len(chains)):
                fmt_b, chain_b = chains[j]
                if set(chain_a) & set(chain_b):
                    overlaps.append((chains[i], chains[j]))
        return overlaps

    def run(self):
        fh, data = self._load()
        try:
            blocks = self.identify_blocks(data)
            chains_info = []
            saved_files = []

            for fmt, offsets in blocks.items():
                chains = self.chain_blocks(offsets)
                for idx, chain in enumerate(chains):
                    fragment = self.reassemble_chain(chain, data)
                    if len(fragment) < MIN_AUDIO_BYTES:
                        continue

                    if fmt == "wav": fragment = fix_riff_size(fragment)
                    if fmt == "wma": fragment = fix_asf_size(fragment)

                    fname = f"{os.path.basename(self.image_path)}_{fmt}_chain{idx}_{chain[0]}.{fmt}"
                    full = os.path.join(self.output_dir, fname)
                    with open(full, "wb") as f:
                        f.write(fragment)
                    saved_files.append(full)

                    nested = self.nested_extract(fragment, fname)
                    saved_files.extend(nested)

                    chains_info.append((fmt, chain))

            overlaps = self.detect_overlaps(chains_info)
            if overlaps:
                report = os.path.join(self.output_dir, f"{os.path.basename(self.image_path)}_overlap_report.txt")
                with open(report, "w") as f:
                    for a, b in overlaps:
                        f.write(f"Overlap between {a} and {b}\n")
                saved_files.append(report)

            return saved_files

        finally:
            if isinstance(data, mmap.mmap): data.close()
            if fh: fh.close()

# ---------------- THIS IS THE MISSING PART ----------------
# This function is required by signature_carver.py to run this module.

def carve_advanced(input_path: str, output_path: str) -> List[Dict]:
    """
    Adapter to run FragmentedCarver and return the standard List[Dict] report.
    """
    report = []
    try:
        if not os.path.exists(input_path):
            return [{"error": "Input file not found."}]

        # Create a dedicated subdirectory for these advanced results
        specialized_out = os.path.join(output_path, 'advanced_audio')
        
        carver = FragmentedCarver(input_path, specialized_out)
        saved_paths = carver.run()
        
        for path in saved_paths:
            # We skip the text report in the main listing
            if path.endswith("_overlap_report.txt"):
                continue 
                
            try:
                fname = os.path.basename(path)
                ext = fname.split('.')[-1].upper() if '.' in fname else "UNKNOWN"
                size = os.path.getsize(path)
                
                report.append({
                    "filename": fname,
                    "type": f"{ext} (Adv. L2-L5)",
                    "size_bytes": size,
                    "details": "Recovered via FragmentedCarver"
                })
            except OSError:
                continue

    except Exception as e:
        return [{"error": f"Advanced Audio Carving failed: {str(e)}"}]
    
    return report