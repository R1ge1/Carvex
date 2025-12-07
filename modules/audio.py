# modules/audio_extractor.py
"""
Extraction-only audio carver (L0 -> L5)
- Extracts header-based files (L0)
- Extracts contiguous and block-chained fragments (L1/L2)
- Produces partial outputs when fragments are missing (L3)
- Recursively finds nested files inside extracted fragments (L4)
- Detects overlapping / braided fragments and reports them (L5)

Usage:
    from modules.audio_extractor import AudioExtractor
    ex = AudioExtractor("L2_Audio.dd", "outdir", block_size=64*1024, debug=False)
    saved_paths = ex.run()   # returns list of saved file paths + reports
"""

import os
import re
import mmap
import uuid
import struct
import json
from collections import defaultdict
from datetime import datetime

# ---------- Configuration ----------
DEFAULT_BLOCK_SIZE = 64 * 1024   # 64KB
MAX_EXTRACT_SIZE = 50 * 1024 * 1024  # 50 MB per saved candidate
MIN_AUDIO_BYTES = 256  # very small fragments ignored
MAX_GAP_BLOCKS = 3     # join blocks within this many block gaps when forming chains
RECURSIVE_DEPTH = 2    # nested extraction depth

# ---------- Signatures ----------
FILE_SIGNATURES = {
    "mp3": {"hdr": b"ID3", "type": "stream"},
    "wav": {"hdr": b"RIFF", "foot": b"WAVE", "type": "container"},
    "au":  {"hdr": b".snd", "type": "container"},
    "wma": {"hdr": b"\x30\x26\xb2\x75\x8e\x66\xcf\x11", "type": "asf"},
}

# ---------- Validators ----------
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

# ---------- Container fixers (light) ----------
def fix_riff_size(bs):
    if not bs.startswith(b"RIFF") or len(bs) < 12:
        return bs
    total = len(bs) - 8
    try:
        return bs[:4] + struct.pack("<I", total) + bs[8:]
    except Exception:
        return bs

def fix_asf_size(bs):
    sig = b"\x30\x26\xb2\x75\x8e\x66\xcf\x11"
    if not bs.startswith(sig) or len(bs) < 24:
        return bs
    try:
        return bs[:16] + struct.pack("<Q", len(bs)) + bs[24:]
    except Exception:
        return bs

# ---------- Utilities ----------
def _unique_name(base, ext, outdir):
    """Return a filename not colliding in outdir."""
    safe_base = base.replace(" ", "_")
    candidate = f"{safe_base}.{ext}"
    i = 1
    while os.path.exists(os.path.join(outdir, candidate)):
        candidate = f"{safe_base}_{i}.{ext}"
        i += 1
    return candidate

def _write_file(path, data):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return path

# ---------- Main extractor ----------
class AudioExtractor:
    def __init__(self, image_path, output_dir, block_size=DEFAULT_BLOCK_SIZE, debug=False):
        self.image_path = image_path
        self.output_dir = output_dir
        self.block_size = block_size
        self.debug = debug
        os.makedirs(self.output_dir, exist_ok=True)

    def _open_mmap_or_bytes(self):
        f = open(self.image_path, "rb")
        try:
            mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
            return f, mm
        except Exception:
            # fallback to read into memory
            f.seek(0)
            data = f.read()
            f.close()
            return None, data

    # L0 - header/footer carving (extract contiguous ranges)
    def _carve_by_signature(self, data):
        saved = []
        for fmt, sig in FILE_SIGNATURES.items():
            hdr = sig["hdr"]
            foot = sig.get("foot")
            pos = 0
            while True:
                pos = data.find(hdr, pos)
                if pos == -1:
                    break
                # find footer if present
                if foot:
                    foot_rel = data.find(foot, pos + len(hdr))
                    if foot_rel != -1:
                        end = pos + foot_rel + len(foot)
                    else:
                        end = min(pos + MAX_EXTRACT_SIZE, len(data))
                else:
                    end = min(pos + MAX_EXTRACT_SIZE, len(data))
                fragment = data[pos:end]
                if len(fragment) >= MIN_AUDIO_BYTES and VALIDATORS.get(fmt, lambda x: True)(fragment[:8192]):
                    if fmt == "wav":
                        fragment = fix_riff_size(fragment)
                    if fmt == "wma":
                        fragment = fix_asf_size(fragment)
                    base = f"{os.path.basename(self.image_path)}_{fmt}_L0_{pos}"
                    fname = _unique_name(base, fmt, self.output_dir)
                    path = os.path.join(self.output_dir, fname)
                    _write_file(path, fragment)
                    saved.append(path)
                    if self.debug:
                        print(f"[L0] Saved {path} len={len(fragment)}")
                pos = end
        return saved

    # identify blocks that contain headers (L2)
    def _identify_blocks(self, data):
        blocks = defaultdict(list)  # fmt -> list of block offsets
        size = len(data)
        bsize = self.block_size
        for off in range(0, size, bsize):
            block = data[off: off + bsize]
            for fmt, sig in FILE_SIGNATURES.items():
                if sig["hdr"] in block:
                    blocks[fmt].append(off)
                    if self.debug:
                        print(f"[identify_blocks] {fmt} at offset {off}")
        return blocks

    # chain block offsets into contiguous chains using MAX_GAP_BLOCKS heuristic
    def _chain_blocks(self, offsets):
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

    # reassemble chain into bytes by concatenating blocks and inserting zero-padding for gaps (L3)
    def _reassemble_chain(self, chain, full_data):
        if not chain:
            return b""
        start = chain[0]
        end = chain[-1] + self.block_size
        out = bytearray()
        for off in range(start, end, self.block_size):
            if off in chain:
                out.extend(full_data[off: off + self.block_size])
            else:
                # gap: insert zeros as placeholder (helps WAV playback)
                out.extend(b'\x00' * self.block_size)
        return bytes(out[:MAX_EXTRACT_SIZE])

    # nested extraction (L4) - scan candidate bytes for inner signatures and save them
    def _recursive_nested_extract(self, candidate_bytes, label, depth=0):
        if depth >= RECURSIVE_DEPTH:
            return []
        saved = []
        for fmt, sig in FILE_SIGNATURES.items():
            hdr = sig["hdr"]
            for m in re.finditer(re.escape(hdr), candidate_bytes):
                pos = m.start()
                end = min(pos + MAX_EXTRACT_SIZE, len(candidate_bytes))
                fragment = candidate_bytes[pos:end]
                if len(fragment) < MIN_AUDIO_BYTES:
                    continue
                validator = VALIDATORS.get(fmt, lambda x: True)
                if not validator(fragment[:8192]):
                    continue
                if fmt == "wav":
                    fragment = fix_riff_size(fragment)
                if fmt == "wma":
                    fragment = fix_asf_size(fragment)
                base = f"{label}_nested_{fmt}_{pos}"
                fname = _unique_name(base, fmt, self.output_dir)
                path = os.path.join(self.output_dir, fname)
                _write_file(path, fragment)
                saved.append(path)
                if self.debug:
                    print(f"[L4] Nested saved: {path}")
                # recurse deeper
                saved.extend(self._recursive_nested_extract(fragment, base, depth + 1))
        return saved

    # main run method (progressive, extraction-only)
    def run(self):
        fh, data = self._open_mmap_or_bytes()
        try:
            if self.debug:
                print("[run] Starting extraction for:", self.image_path)
            saved_paths = []

            # L0 pass: contiguous header/footer extraction
            l0_saved = self._carve_by_signature(data)
            saved_paths.extend(l0_saved)

            # L2/L3: block-based identification and chain reassemble (extraction-only)
            blocks = self._identify_blocks(data)
            all_chains_info = []  # store (fmt, chain) for overlap detection
            for fmt, offsets in blocks.items():
                if not offsets:
                    continue
                chains = self._chain_blocks(offsets)
                for idx, chain in enumerate(chains):
                    candidate = self._reassemble_chain(chain, data)
                    if len(candidate) < MIN_AUDIO_BYTES:
                        continue
                    validator = VALIDATORS.get(fmt, lambda x: True)
                    # Save candidate even if validator weakly fails — because we want fragments
                    if fmt == "wav":
                        candidate = fix_riff_size(candidate)
                    if fmt == "wma":
                        candidate = fix_asf_size(candidate)
                    base = f"{os.path.basename(self.image_path)}_{fmt}_chain{idx}_{chain[0]}"
                    fname = _unique_name(base, fmt, self.output_dir)
                    path = os.path.join(self.output_dir, fname)
                    _write_file(path, candidate)
                    saved_paths.append(path)
                    if self.debug:
                        print(f"[L2/L3] Saved candidate {path} chain_len={len(chain)}")
                    # L4 nested scan
                    nested = self._recursive_nested_extract(candidate, base, depth=0)
                    saved_paths.extend(nested)
                    all_chains_info.append((fmt, chain))

            # L5: overlap detection - detect chains that share block offsets
            overlaps = []
            for i in range(len(all_chains_info)):
                for j in range(i+1, len(all_chains_info)):
                    fmt_a, chain_a = all_chains_info[i]
                    fmt_b, chain_b = all_chains_info[j]
                    if set(chain_a) & set(chain_b):
                        overlaps.append(((fmt_a, chain_a), (fmt_b, chain_b)))
            if overlaps:
                ov_path = os.path.join(self.output_dir, f"{os.path.basename(self.image_path)}_overlap_report.txt")
                with open(ov_path, "w", encoding="utf-8") as f:
                    f.write(f"Overlap report for {os.path.basename(self.image_path)}\n")
                    f.write(f"Generated: {datetime.utcnow().isoformat()}Z\n\n")
                    for (a, b) in overlaps:
                        fa, ca = a
                        fb, cb = b
                        f.write(f"Overlap: {fa} chain blocks {ca[:8]}...  vs {fb} chain blocks {cb[:8]}...\n")
                saved_paths.append(ov_path)

            # Carving summary/report
            report_path = os.path.join(self.output_dir, f"{os.path.basename(self.image_path)}_carving_report")
            report_txt = report_path + ".txt"
            report_json = report_path + ".json"
            try:
                with open(report_txt, "w", encoding="utf-8") as f:
                    f.write(f"Carving Report - {os.path.basename(self.image_path)}\n")
                    f.write(f"Generated: {datetime.utcnow().isoformat()}Z\n\n")
                    f.write(f"Saved {len(saved_paths)} items:\n")
                    for p in saved_paths:
                        f.write(f"- {p}\n")
                with open(report_json, "w", encoding="utf-8") as f:
                    json.dump({
                        "image": os.path.basename(self.image_path),
                        "generated": datetime.utcnow().isoformat() + "Z",
                        "items_saved": saved_paths
                    }, f, indent=2)
                saved_paths.extend([report_txt, report_json])
            except Exception:
                # non-fatal
                pass

            return saved_paths
        finally:
            if isinstance(data, mmap.mmap):
                data.close()
            if fh:
                fh.close()
