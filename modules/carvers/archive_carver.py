import os
import re
import mmap
import struct
import zlib
from typing import List, Dict

# --- Validation Functions for Specific Archive Formats ---

def is_valid_7z_header(mm: mmap.mmap, pos: int) -> bool:
    """Validates a 7z header by calculating and comparing the CRC checksum."""
    if pos + 32 > len(mm): return False
    try:
        stored_crc = struct.unpack('<I', mm[pos+8:pos+12])[0]
        crc_data = mm[pos+12:pos+32]
        return stored_crc == zlib.crc32(crc_data)
    except (struct.error, IndexError): return False

def is_valid_wim_header(mm: mmap.mmap, pos: int) -> bool:
    """Validates a WIM header by checking for plausible header size and version fields."""
    if pos + 24 > len(mm): return False
    try:
        header_size = struct.unpack('<I', mm[pos+4:pos+8])[0]
        wim_version = struct.unpack('<I', mm[pos+12:pos+16])[0]
        if not (24 <= header_size <= 256): return False
        if not (0x10000 <= wim_version <= 0x20000): return False
        return True
    except (struct.error, IndexError): return False

def is_valid_tar_header(block: bytes) -> bool:
    """Validates a 512-byte TAR header block by calculating and comparing its checksum."""
    if len(block) < 512 or block[257:262] != b'ustar':
        return False
    try:
        stored_checksum = int(block[148:154].strip(b'\x00').decode('ascii'), 8)
        header_copy = bytearray(block)
        header_copy[148:156] = b' ' * 8  # The checksum field is blanked for calculation.
        calculated_checksum = sum(header_copy)
        return stored_checksum == calculated_checksum
    except (ValueError, UnicodeDecodeError):
        return False

# --- Helper Functions ---

def _find_next_boundary(mm: mmap.mmap, current_pos: int, all_headers: List[bytes]) -> int:
    """Finds the start of the next known archive header to define a file's end boundary."""
    next_pos = -1
    for header in all_headers:
        found = mm.find(header, current_pos + 1)
        if found != -1 and (next_pos == -1 or found < next_pos):
            next_pos = found
    return next_pos if next_pos != -1 else len(mm)

def _save_file(output_dir: str, base_name: str, ext: str, data: bytes) -> str:
    """Saves carved data to a dedicated 'archives' subdirectory, avoiding filename conflicts."""
    category_path = os.path.join(output_dir, 'archives')
    os.makedirs(category_path, exist_ok=True)
    filepath = os.path.join(category_path, f"{base_name}.{ext}")
    count = 1
    while os.path.exists(filepath):
        filepath = os.path.join(category_path, f"{base_name}_{count}.{ext}")
        count += 1
    with open(filepath, "wb") as f: f.write(data)
    return filepath

# --- Specialized Carving Functions for Each Archive Type ---

def _carve_zip(mm: mmap.mmap, report: List, found: set, headers: List[bytes], out: str):
    """Carves ZIP files using a reliable header-to-footer search."""
    for match in re.finditer(b'PK\x03\x04', mm):
        pos = match.start()
        if pos in found: continue
        end_pos = mm.find(b'PK\x05\x06', pos + 4)
        if end_pos != -1:
            end_pos += 22
            data = mm[pos:end_pos]
            filepath = _save_file(out, f"zip_{pos}", "zip", data)
            if filepath:
                report.append(f"SUCCESS: Found ZIP at {pos} -> {filepath}")
                found.add(pos)

def _carve_wim(mm: mmap.mmap, report: List, found: set, headers: List[bytes], out: str):
    """Carves WIM files by reading the file size declared in the header."""
    for match in re.finditer(b'MSWIM\x00\x00\x00', mm):
        pos = match.start();
        if pos in found: continue
        if is_valid_wim_header(mm, pos):
            size = struct.unpack('<I', mm[pos+8:pos+12])[0]
            if size > 0 and pos + size <= len(mm):
                data = mm[pos:pos+size]
                filepath = _save_file(out, f"wim_{pos}", "wim", data);
                if filepath: report.append(f"SUCCESS: Found WIM at {pos} -> {filepath}"); found.add(pos)

def _carve_7z(mm: mmap.mmap, report: List, found: set, headers: List[bytes], out: str):
    """Carves 7z files from a validated header to the next known file boundary."""
    for match in re.finditer(b'7z\xbc\xaf\x27\x1c', mm):
        pos = match.start();
        if pos in found: continue
        if is_valid_7z_header(mm, pos):
            end_pos = _find_next_boundary(mm, pos, headers)
            data = mm[pos:end_pos]
            filepath = _save_file(out, f"7z_{pos}", "7z", data)
            if filepath: report.append(f"SUCCESS: Found 7z at {pos} -> {filepath}"); found.add(pos)

def _carve_gz(mm: mmap.mmap, report: List, found: set, headers: List[bytes], out: str):
    """Carves GZ files by decompressing the stream to find its exact end."""
    for match in re.finditer(b'\x1f\x8b\x08', mm):
        pos = match.start();
        if pos in found: continue
        end_boundary = _find_next_boundary(mm, pos, headers)
        try:
            decompressor = zlib.decompressobj(16 + zlib.MAX_WBITS)
            chunk = mm[pos:end_boundary]
            decompressor.decompress(chunk)
            exact_size = len(chunk) - len(decompressor.unused_data)
            if exact_size > 18:
                data = chunk[:exact_size]
                filepath = _save_file(out, f"gz_{pos}", "gz", data)
                if filepath: report.append(f"SUCCESS: Found GZ at {pos} -> {filepath}"); found.add(pos)
        except zlib.error: continue

def _carve_tar(mm: mmap.mmap, report: List, found: set, headers: List[bytes], out: str):
    """Carves TAR archives by validating and chaining together 512-byte blocks."""
    pos = 0
    while True:
        ustar_pos = mm.find(b'ustar\x00', pos);
        if ustar_pos == -1: break
        start_pos = ustar_pos - 257
        if start_pos in found or start_pos < 0 or start_pos % 512 != 0: pos = ustar_pos + 1; continue
        header_block = mm[start_pos : start_pos + 512]
        if is_valid_tar_header(header_block):
            try:
                current_pos = start_pos; total_size = 0
                while current_pos + 512 <= len(mm):
                    block = mm[current_pos:current_pos+512]
                    if is_valid_tar_header(block):
                        filesize = int(block[124:136].strip(b'\x00').decode('ascii'), 8)
                        block_chain_size = 512 + ((filesize + 511) & ~511)
                        total_size += block_chain_size
                        current_pos += block_chain_size
                    else:
                        if block == b'\x00' * 512 and mm[current_pos+512:current_pos+1024] == b'\x00'*512: total_size += 1024
                        break
                if total_size > 0:
                    data = mm[start_pos : start_pos + total_size]
                    filepath = _save_file(out, f"tar_{start_pos}", "tar", data)
                    if filepath: report.append(f"SUCCESS: Found TAR at {start_pos} -> {filepath}"); found.add(start_pos)
            except (ValueError, UnicodeDecodeError): pass
        pos = ustar_pos + 1

def _carve_boundary(mm: mmap.mmap, report: List, found: set, headers: List[bytes], out: str, file_type: str, sig: bytes):
    """A generic carver for simple formats (like RAR) that carves to the next known boundary."""
    for match in re.finditer(re.escape(sig), mm):
        pos = match.start();
        if pos in found: continue
        end_pos = _find_next_boundary(mm, pos, headers)
        if end_pos > pos:
            data = mm[pos:end_pos]
            filepath = _save_file(out, f"{file_type}_{pos}", file_type, data)
            if filepath: report.append(f"SUCCESS: Found {file_type.upper()} at {pos} -> {filepath}"); found.add(pos)

def _carve_bz2(mm: mmap.mmap, report: List, found: set, headers: List[bytes], out: str):
    """A more specific carver for BZ2 that validates the compression level digit to reduce false positives."""
    for match in re.finditer(b'BZh[1-9]', mm):
        pos = match.start()
        if pos in found: continue
        end_pos = _find_next_boundary(mm, pos, headers)
        if end_pos > pos:
            data = mm[pos:end_pos]
            filepath = _save_file(out, f"bz2_{pos}", "bz2", data)
            if filepath:
                report.append(f"SUCCESS: Found BZ2 at {pos} -> {filepath}")
                found.add(pos)


def _run_archive_carving_logic(input_file: str, output_dir: str) -> List[str]:
    """
    This is called by the new contract function, returning a simple list of strings.
    """
    signatures = {
        'zip': b'PK\x03\x04', 'rar': b'Rar!\x1a\x07', '7z': b'7z\xbc\xaf\x27\x1c',
        'bz2': b'BZh', 'gz': b'\x1f\x8b\x08', 'wim': b'MSWIM\x00\x00\x00', 'tar': b'ustar\x00'
    }
    boundary_headers = list(signatures.values())
    report, found_positions = [], set()
    try:
        with open(input_file, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
            _carve_zip(mm, report, found_positions, boundary_headers, output_dir)
            _carve_wim(mm, report, found_positions, boundary_headers, output_dir)
            _carve_7z(mm, report, found_positions, boundary_headers, output_dir)
            _carve_gz(mm, report, found_positions, boundary_headers, output_dir)
            _carve_tar(mm, report, found_positions, boundary_headers, output_dir)
            _carve_boundary(mm, report, found_positions, boundary_headers, output_dir, 'rar', signatures['rar'])
            _carve_bz2(mm, report, found_positions, boundary_headers, output_dir)
    except Exception as e:
        report.append(f"ERROR: A critical error occurred in archive carver: {e}")
    return report

def carve(input_file_path: str, output_dir_path: str) -> List[Dict]:
    
    string_report = _run_archive_carving_logic(input_file_path, output_dir_path)
    
    # 1. Transform the simple string report into the standardized dictionary format.
    dict_report = []
    for line in string_report:
        if line.startswith("SUCCESS"):
            try:
                parts = line.split(' -> ')
                filepath = parts[1]
                details_part = parts[0]
                
                file_type_match = re.search(r'Found (\w+)', details_part)
                offset_match = re.search(r'at (\d+)', details_part)
                
                dict_report.append({
                    "filename": os.path.basename(filepath),
                    "type": f"{file_type_match.group(1).upper()} Archive",
                    "size_bytes": os.path.getsize(filepath) if os.path.exists(filepath) else 0,
                    "details": f"Found at offset {offset_match.group(1)}" if offset_match else "N/A"
                })
            except Exception:
                # If parsing fails for any reason, skip the line.
                continue
        elif line.startswith("ERROR"):
            dict_report.append({"error": line})
            
    # 2. Return the standardized report for the main application.
    return dict_report

