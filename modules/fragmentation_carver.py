# fragmentation_carver.py
"""
Full Option A: Advanced Fragmentation Carver (L2 -> L5)
- L2: non-sequential OOXML/OLE/PDF reconstruction
- L3: missing fragments zero-fill repair
- L5: braided/interleaved fragment separation
- L4: nested file extraction
"""

import os
import struct
import io
import zipfile
import hashlib
from collections import defaultdict, namedtuple
from .signatures import FILE_SIGNATURES

Fragment = namedtuple("Fragment", ["start", "end", "data"])

# -------------------------
# Signatures
# -------------------------
EOCD_SIG = b'PK\x05\x06'
CD_SIG = b'PK\x01\x02'
LFH_SIG = b'PK\x03\x04'
OLE_MAGIC = b'\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1'
PDF_SIG = b'%PDF-'
PDF_EOF = b'%%EOF'

# -------------------------
# Utility Functions
# -------------------------
def find_offsets(data: bytes, signature: bytes):
    offs = []
    start = 0
    while True:
        idx = data.find(signature, start)
        if idx == -1:
            break
        offs.append(idx)
        start = idx + 1
    return offs

def merge_fragments(data, offsets, pre=0, post=0):
    frags = []
    for o in offsets:
        s = max(0, o - pre)
        e = min(len(data), o + post)
        frags.append(Fragment(s, e, data[s:e]))
    return sorted(frags, key=lambda f: f.start)

def sha1_bytes(b: bytes, n=256):
    return hashlib.sha1(b[:n]).hexdigest()

def correct_eocd(cd_start, eocd_pos, blob):
    try:
        corrected = bytearray(blob)
        corrected[eocd_pos + 16:eocd_pos + 20] = struct.pack("<I", cd_start)
        return bytes(corrected)
    except Exception:
        return blob

def is_valid_type(blob: bytes, typ: str):
    meta = FILE_SIGNATURES.get(typ)
    if not meta:
        return False
    try:
        return meta['validator'](blob, typ)
    except:
        return False

# -------------------------
# L2 OOXML Reconstruction
# -------------------------
def reconstruct_ooxml(data, start_offset):
    eocd_pos = data.find(EOCD_SIG, start_offset)
    if eocd_pos == -1 or eocd_pos + 22 > len(data):
        return None

    eocd_record = data[eocd_pos:eocd_pos + 22]
    cd_size, cd_start = struct.unpack("<II", eocd_record[12:20])
    if cd_start >= eocd_pos or cd_start < 0:
        cd_start = data.find(CD_SIG, start_offset)
        if cd_start == -1:
            cd_start = 0

    lfh_offsets = find_offsets(data[start_offset:eocd_pos], LFH_SIG)
    frags = merge_fragments(data, [start_offset + o for o in lfh_offsets])

    blob_parts = []
    cur = frags[0].start
    for f in frags:
        if f.start > cur:
            blob_parts.append(b'\x00' * (f.start - cur))
        blob_parts.append(f.data)
        cur = f.end
    stitched = b''.join(blob_parts)

    stitched = correct_eocd(cd_start - frags[0].start, stitched.find(EOCD_SIG), stitched)

    try:
        with zipfile.ZipFile(io.BytesIO(stitched), 'r') as zf:
            if zf.testzip() is None:
                return stitched
            else:
                return None
    except:
        return None

# -------------------------
# L2 Fragment Collectors
# -------------------------
def collect_ooxml_fragments(data):
    lfh = find_offsets(data, LFH_SIG)
    cd = find_offsets(data, CD_SIG)
    eocd = find_offsets(data, EOCD_SIG)
    all_offsets = sorted(set(lfh + cd + eocd))
    return merge_fragments(data, all_offsets, pre=16, post=8192)

def collect_ole_fragments(data):
    offs = find_offsets(data, OLE_MAGIC)
    return merge_fragments(data, offs, pre=0, post=16384)

def collect_pdf_fragments(data):
    pdf_starts = find_offsets(data, PDF_SIG)
    pdf_ends = find_offsets(data, PDF_EOF)
    all_offsets = sorted(set(pdf_starts + pdf_ends))
    return merge_fragments(data, all_offsets, pre=0, post=16384)

# -------------------------
# L3 Zero-fill Repair
# -------------------------
def zero_fill_between_fragments(data, frag_list):
    if not frag_list:
        return None
    frags = sorted(frag_list, key=lambda f: f.start)
    parts = []
    cur_pos = frags[0].start
    for f in frags:
        if f.start > cur_pos:
            parts.append(b'\x00' * (f.start - cur_pos))
        parts.append(f.data if f.data is not None else b'')
        cur_pos = f.end
    return b''.join(parts)

def attempt_zip_repair(blob):
    eocd_pos = blob.find(EOCD_SIG)
    if eocd_pos == -1:
        return None
    cd_start_guess = blob.find(CD_SIG)
    if cd_start_guess == -1:
        return None
    stitched = correct_eocd(cd_start_guess, eocd_pos, blob)
    try:
        with zipfile.ZipFile(io.BytesIO(stitched), 'r') as zf:
            if zf.testzip() is None:
                return stitched
            else:
                return None
    except:
        return None

# -------------------------
# L5 Braided Reconstruction
# -------------------------
def separate_braided_sequence(data, merged_ranges):
    BLOCK = 4096
    if not merged_ranges:
        return []
    blocks = []
    for s, e in merged_ranges:
        pos = s
        while pos < e:
            blk = data[pos:pos + BLOCK]
            blocks.append((pos, blk))
            pos += BLOCK
    clusters = defaultdict(list)
    for pos, blk in blocks:
        clusters[sha1_bytes(blk, n=256)].append((pos, blk))
    streams = []
    for blks in clusters.values():
        blks_sorted = sorted(blks, key=lambda x: x[0])
        streams.append(b''.join([b for _, b in blks_sorted]))
    return streams

# -------------------------
# AdvancedDocumentCarver
# -------------------------
class AdvancedDocumentCarver:
    def __init__(self, input_data, base_output_dir, signature_carver_func):
        self.data = input_data
        self.base_output_dir = base_output_dir
        self.signature_carver = signature_carver_func
        self.report = []
        self.recovered_files = []

    def carve_documents(self):
        self.carve_l2()
        self.carve_l3()
        self.carve_l5()
        self.carve_l4()
        return self.report

    # -------------------------
    # L2
    # -------------------------
    def carve_l2(self):
        # OOXML
        ooxml_frags = collect_ooxml_fragments(self.data)
        for frag in ooxml_frags:
            for typ in ['docx', 'xlsx', 'pptx']:
                res = reconstruct_ooxml(self.data, frag.start)
                if res and is_valid_type(res, typ):
                    path = self._write_file(res, f"L2_{typ}_{frag.start}.{typ}", f"L2/{typ.upper()}")
                    self.recovered_files.append(path)
                    self.report.append(f"[L2] {typ} recovered -> {path}")

        # OLE
        ole_frags = collect_ole_fragments(self.data)
        for frag in ole_frags:
            stitched = b''.join([f.data for f in ole_frags])
            for typ in ['doc', 'xls', 'ppt']:
                if is_valid_type(stitched, typ):
                    path = self._write_file(stitched, f"L2_OLE_{typ}_{frag.start}.{typ}", f"L2/OLE/{typ.upper()}")
                    self.recovered_files.append(path)
                    self.report.append(f"[L2] {typ} OLE recovered -> {path}")

        # PDF
        pdf_frags = collect_pdf_fragments(self.data)
        for frag in pdf_frags:
            start_w = max(0, frag.start - 512*1024)
            end_w = min(len(self.data), frag.end + 512*1024)
            candidate = self.data[start_w:end_w]
            if PDF_SIG in candidate and PDF_EOF in candidate and is_valid_type(candidate, 'pdf'):
                path = self._write_file(candidate, f"L2_pdf_{start_w}.pdf", f"L2/PDF")
                self.recovered_files.append(path)
                self.report.append(f"[L2] PDF recovered -> {path}")

    # -------------------------
    # L3
    # -------------------------
    def carve_l3(self):
        eocd_offsets = find_offsets(self.data, EOCD_SIG)
        for eocd in eocd_offsets:
            window = 512*1024
            start_w = max(0, eocd - window)
            candidates = find_offsets(self.data[start_w:eocd], LFH_SIG)
            if not candidates:
                continue
            fragments = [Fragment(start_w + c, min(len(self.data), start_w + c + 4096), self.data[start_w + c:start_w + c + 4096]) for c in candidates]
            stitched = zero_fill_between_fragments(self.data, fragments)
            repaired = attempt_zip_repair(stitched)
            if repaired:
                for typ in ['docx', 'xlsx', 'pptx']:
                    if is_valid_type(repaired, typ):
                        path = self._write_file(repaired, f"L3_repaired_{typ}_{start_w}.{typ}", f"L3/{typ.upper()}")
                        self.recovered_files.append(path)
                        self.report.append(f"[L3] {typ} repaired -> {path}")

    # -------------------------
    # L5
    # -------------------------
    def carve_l5(self):
        scan_step = 64*1024
        data_len = len(self.data)
        for region_start in range(0, data_len, scan_step):
            region_end = min(data_len, region_start + scan_step)
            region = self.data[region_start:region_end]
            headers = region.count(LFH_SIG) + region.count(OLE_MAGIC) + region.count(PDF_SIG)
            if headers < 2:
                continue
            offsets = []
            for sig in [LFH_SIG, CD_SIG, EOCD_SIG, OLE_MAGIC, PDF_SIG]:
                offsets.extend([region_start + o for o in find_offsets(region, sig)])
            merged_ranges = [(max(region_start, o - 4096), min(region_end, o + 4096)) for o in offsets]
            streams = separate_braided_sequence(self.data, merged_ranges)
            for idx, stream in enumerate(streams):
                for typ in ['docx','xlsx','pptx','doc','xls','ppt','pdf']:
                    if is_valid_type(stream, typ):
                        ext = 'pdf' if typ=='pdf' else typ
                        path = self._write_file(stream, f"L5_braided_{typ}_{region_start}_{idx}.{ext}", f"L5/{typ.upper()}")
                        self.recovered_files.append(path)
                        self.report.append(f"[L5] {typ} braided -> {path}")

    # -------------------------
    # L4 nested
    # -------------------------
    def carve_l4(self):
        container_types = ['pdf','docx','xlsx','pptx','doc','xls','ppt']
        for file_path in self.recovered_files:
            file_type = file_path.split('.')[-1].lower()
            if file_type not in container_types:
                continue
            try:
                with open(file_path,'rb') as f:
                    container_data = f.read()
            except IOError:
                continue
            nested_output_dir = os.path.join(self.base_output_dir, f"NESTED_IN_{os.path.basename(file_path)}")
            os.makedirs(nested_output_dir, exist_ok=True)
            nested_report = self.signature_carver(file_path, nested_output_dir, container_data)
            if nested_report:
                self.report.append(f"\n--- [L4 NESTED] Found files within {os.path.basename(file_path)} ---")
                self.report.extend([f"  • Nested: {line}" for line in nested_report])

    # -------------------------
    # Helper to write files
    # -------------------------
    def _write_file(self, data, fname, subdir):
        outdir = os.path.join(self.base_output_dir, subdir)
        os.makedirs(outdir, exist_ok=True)
        path = os.path.join(outdir, fname)
        with open(path,'wb') as f:
            f.write(data)
        return path

# -------------------------
# Main Entry
# -------------------------
def carve_by_fragmentation(input_file, base_output_dir):
    from .signature_carver import carve_by_signature as original_carver
    # L0/L1
    l0_l1_report = original_carver(input_file, base_output_dir)
    # L2 -> L5
    try:
        with open(input_file,'rb') as f:
            data = f.read()
        carver = AdvancedDocumentCarver(data, base_output_dir, original_carver)
        adv_report = carver.carve_documents()
    except Exception as e:
        adv_report = [f"[ERROR] Advanced carving failed: {e}"]
    return l0_l1_report + adv_report
