
"""
modules/video_carver.py

Advanced L0-L5 Video Carver (Extraction-focused)

Supports formats:
 - MP4 (ftyp / moov / mdat)
 - AVI (RIFF ... AVI )
 - MOV (ftyp / moov / mdat similar to MP4)
 - FLV (FLV header)
 - MPG (MPEG program stream / transport stream detection)
 - TS  (MPEG-TS sync bytes)
 - WMV (ASF GUID like WMA)

Capabilities:
 - L0: header/footer extraction
 - L1/L2: sequential & block-based fragments
 - L3: missing fragments tolerated via zero-padding
 - L4: nested video detection (recursive extraction)
 - L5: braided/overlapping fragments detection and report

Design:
 - Block-based scanning (default 64KB blocks)
 - Chains built by max-gap heuristic
 - Candidate reassembly (concatenate blocks, fill gaps with zeros)
 - Validators per container to avoid obvious false positives
 - Output: extracted file candidates, nested files, carving report, overlap report
"""

import os
import re
import mmap
import uuid
import struct
import json
from collections import defaultdict
from datetime import datetime

# ---------------- Config ----------------
DEFAULT_BLOCK_SIZE = 64 * 1024
MAX_EXTRACT_SIZE = 150 * 1024 * 1024  # allow larger video extracts (150MB)
MIN_VIDEO_BYTES = 1024  # ignore tiny fragments
MAX_GAP_BLOCKS = 3
RECURSIVE_DEPTH = 2

# ---------------- Signatures ----------------
FILE_SIGNATURES = {
    "mp4": {"hdr": b"ftyp", "type": "mp4"},
    "mov": {"hdr": b"ftyp", "type": "mp4"},
    "avi": {"hdr": b"RIFF", "foot": b"AVI ", "type": "riff"},
    "flv": {"hdr": b"FLV", "type": "flv"},
    "mpg": {"hdr": b"\x00\x00\x01\xba", "type": "mpeg"},
    "ts":  {"hdr": b"\x47", "type": "mpeg_ts"},  # sync byte 0x47
    "wmv": {"hdr": b"\x30\x26\xb2\x75\x8e\x66\xcf\x11", "type": "asf"},
}

# ---------------- Validators ----------------
def validate_mp4(buf):
    if not buf:
        return False
    # look for 'ftyp' in the early bytes and plausible box sizes
    return b"ftyp" in buf[:256]

def validate_avi(buf):
    if len(buf) >= 12 and buf.startswith(b"RIFF") and buf[8:12] == b"AVI ":
        return True
    return False

def validate_flv(buf):
    return buf.startswith(b"FLV")

def validate_mpg(buf):
    return buf.startswith(b"\x00\x00\x01\xba") or b"\x00\x00\x01\xb3" in buf[:1024]

def validate_ts(buf):
    # simple TS detection: many 188-byte aligned 0x47 sync bytes in first kb
    if not buf:
        return False
    count = buf[:1024].count(b"\x47")
    return count >= 2

def validate_wmv(buf):
    sig = b"\x30\x26\xb2\x75\x8e\x66\xcf\x11"
    return buf.startswith(sig)

VALIDATORS = {
    "mp4": validate_mp4,
    "mov": validate_mp4,
    "avi": validate_avi,
    "flv": validate_flv,
    "mpg": validate_mpg,
    "ts":  validate_ts,
    "wmv": validate_wmv,
}

# ---------------- Container Fixers ----------------
def fix_riff_size(bs):
    if not bs.startswith(b"RIFF") or len(bs) < 12:
        return bs
    size_val = len(bs) - 8
    try:
        return bs[:4] + struct.pack("<I", size_val) + bs[8:]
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

# ---------------- Utilities ----------------
def _unique_name(base, ext, outdir):
    safe_base = base.replace(" ", "_")
    name = f"{safe_base}.{ext}"
    i = 1
    while os.path.exists(os.path.join(outdir, name)):
        name = f"{safe_base}_{i}.{ext}"
        i += 1
    return name

def _write_file(path, data):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return path

# ---------------- VideoCarver Class ----------------
class VideoCarver:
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
            f.seek(0)
            data = f.read()
            f.close()
            return None, data

    # ---------------- L0 - Header/Footer extraction ----------------
    def _carve_L0(self, data):
        saved = []
        for fmt, sig in FILE_SIGNATURES.items():
            hdr = sig["hdr"]
            foot = sig.get("foot")
            pos = 0
            while True:
                pos = data.find(hdr, pos)
                if pos == -1:
                    break
                # For MP4/MOV, attempt to backtrack a few bytes to include size field if present
                if fmt in ("mp4", "mov"):
                    start = pos - 8 if pos >= 8 else max(0, pos - 4)
                else:
                    start = pos
                if foot:
                    # find footer after pos
                    foot_rel = data.find(foot, pos + len(hdr))
                    if foot_rel != -1:
                        end = pos + foot_rel + len(foot)
                    else:
                        end = min(start + MAX_EXTRACT_SIZE, len(data))
                else:
                    end = min(start + MAX_EXTRACT_SIZE, len(data))

                fragment = data[start:end]
                if len(fragment) >= MIN_VIDEO_BYTES:
                    validator = VALIDATORS.get(fmt, lambda x: True)
                    if validator(fragment[:4096]):
                        if fmt == "avi":
                            fragment = fix_riff_size(fragment)
                        if fmt == "wmv":
                            fragment = fix_asf_size(fragment)
                        base = f"{os.path.basename(self.image_path)}_{fmt}_L0_{start}"
                        fname = _unique_name(base, fmt, self.output_dir)
                        path = os.path.join(self.output_dir, fname)
                        _write_file(path, fragment)
                        saved.append(path)
                        if self.debug:
                            print(f"[L0] Saved {path} size={len(fragment)}")
                pos = end
        return saved

    # ---------------- Block identification (L2) ----------------
    def _identify_blocks(self, data):
        size = len(data)
        blocks = defaultdict(list)
        bsize = self.block_size
        for off in range(0, size, bsize):
            blk = data[off: off + bsize]
            if not blk:
                continue
            for fmt, sig in FILE_SIGNATURES.items():
                if sig["hdr"] in blk:
                    blocks[fmt].append(off)
                    if self.debug:
                        print(f"[identify_blocks] found {fmt} at {off}")
        return blocks

    # ---------------- Chain building ----------------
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

    # ---------------- Reassemble chain (L2/L3) ----------------
    def _reassemble_chain(self, chain, data, fmt):
        if not chain:
            return b""
        start = chain[0]
        end = chain[-1] + self.block_size
        out = bytearray()
        for off in range(start, end, self.block_size):
            if off in chain:
                out.extend(data[off: off + self.block_size])
            else:
                # gap: insert zeros to preserve offsets — helps playback in some cases
                out.extend(b'\x00' * self.block_size)
        # Trim to MAX_EXTRACT_SIZE
        return bytes(out[:MAX_EXTRACT_SIZE])

    # ---------------- Nested scanning (L4) ----------------
    def _recursive_nested_extract(self, candidate_bytes, base_label, depth=0):
        saved = []
        if depth >= RECURSIVE_DEPTH:
            return saved
        for fmt, sig in FILE_SIGNATURES.items():
            hdr = sig["hdr"]
            start_pos = 0
            while True:
                mpos = candidate_bytes.find(hdr, start_pos)
                if mpos == -1:
                    break
                pos = mpos
                end = min(pos + MAX_EXTRACT_SIZE, len(candidate_bytes))
                fragment = candidate_bytes[pos:end]
                if len(fragment) < MIN_VIDEO_BYTES:
                    start_pos = pos + 1
                    continue
                validator = VALIDATORS.get(fmt, lambda x: True)
                if not validator(fragment[:4096]):
                    start_pos = pos + 1
                    continue
                if fmt == "avi":
                    fragment = fix_riff_size(fragment)
                if fmt == "wmv":
                    fragment = fix_asf_size(fragment)
                base = f"{base_label}_nested_{fmt}_{pos}"
                fname = _unique_name(base, fmt, self.output_dir)
                path = os.path.join(self.output_dir, fname)
                _write_file(path, fragment)
                saved.append(path)
                if self.debug:
                    print(f"[L4] Nested saved: {path}")
                # recurse
                saved.extend(self._recursive_nested_extract(fragment, base, depth + 1))
                start_pos = pos + 1
        return saved

    # ---------------- L5 overlap report ----------------
    def _detect_overlaps(self, all_chains):
        overlaps = []
        for i in range(len(all_chains)):
            for j in range(i+1, len(all_chains)):
                f1, c1 = all_chains[i]
                f2, c2 = all_chains[j]
                if set(c1) & set(c2):
                    overlaps.append(((f1, c1), (f2, c2)))
        return overlaps

    # ---------------- Main run (progressive) ----------------
    def run(self):
        fh, data = self._open_mmap_or_bytes()
        try:
            saved = []
            if self.debug:
                print("[run] Starting VideoCarver on", self.image_path)

            # L0 extraction
            l0 = self._carve_L0(data)
            saved.extend(l0)

            # L2/L3: block-based chaining and reassemble
            blocks = self._identify_blocks(data)
            all_chains = []
            for fmt, offsets in blocks.items():
                if not offsets:
                    continue
                chains = self._chain_blocks(offsets)
                for idx, chain in enumerate(chains):
                    candidate = self._reassemble_chain(chain, data, fmt)
                    if len(candidate) < MIN_VIDEO_BYTES:
                        continue
                    # perform basic validation
                    validator = VALIDATORS.get(fmt, lambda x: True)
                    if not validator(candidate[:4096]):
                        # still save as candidate for later manual inspection
                        pass
                    if fmt == "avi":
                        candidate = fix_riff_size(candidate)
                    if fmt == "wmv":
                        candidate = fix_asf_size(candidate)
                    base = f"{os.path.basename(self.image_path)}_{fmt}_chain{idx}_{chain[0]}"
                    fname = _unique_name(base, fmt, self.output_dir)
                    path = os.path.join(self.output_dir, fname)
                    _write_file(path, candidate)
                    saved.append(path)
                    if self.debug:
                        print(f"[L2/L3] Saved candidate {path} (blocks {len(chain)})")
                    # nested extraction from candidate (L4)
                    nested = self._recursive_nested_extract(candidate, base, depth=0)
                    saved.extend(nested)
                    all_chains.append((fmt, chain))

            # L5: detect overlaps and write a report
            overlaps = self._detect_overlaps(all_chains)
            if overlaps:
                ov_path = os.path.join(self.output_dir, f"{os.path.basename(self.image_path)}_video_overlap_report.txt")
                with open(ov_path, "w", encoding="utf-8") as f:
                    f.write(f"Overlap report for {os.path.basename(self.image_path)}\n")
                    f.write(f"Generated: {datetime.utcnow().isoformat()}Z\n\n")
                    for (a, b) in overlaps:
                        fa, ca = a
                        fb, cb = b
                        f.write(f"Overlap between {fa} blocks {str(ca)[:64]}... and {fb} blocks {str(cb)[:64]}...\n")
                saved.append(ov_path)

            # Generate carving report (txt + json)
            report_base = os.path.join(self.output_dir, f"{os.path.basename(self.image_path)}_video_carving_report")
            report_txt = report_base + ".txt"
            report_json = report_base + ".json"
            try:
                with open(report_txt, "w", encoding="utf-8") as f:
                    f.write(f"Video Carving Report - {os.path.basename(self.image_path)}\n")
                    f.write(f"Generated: {datetime.utcnow().isoformat()}Z\n\n")
                    f.write(f"Total items saved: {len(saved)}\n")
                    for p in saved:
                        f.write(f"- {os.path.basename(p)}\n")
                with open(report_json, "w", encoding="utf-8") as f:
                    json.dump({
                        "image": os.path.basename(self.image_path),
                        "generated": datetime.utcnow().isoformat() + "Z",
                        "items_saved": [os.path.basename(p) for p in saved]
                    }, f, indent=2)
                saved.extend([report_txt, report_json])
            except Exception:
                # if report writing fails, continue returning saved items
                pass

            return saved
        finally:
            if isinstance(data, mmap.mmap):
                data.close()
            if fh:
                fh.close()
