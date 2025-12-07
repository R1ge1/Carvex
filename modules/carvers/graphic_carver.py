import os
import re
import mmap
import struct
from typing import List, Dict

def _save_file(output_dir, base_name, ext, data):
    """Saves carved data to a dedicated 'graphics' subdirectory, avoiding filename conflicts."""
    category_path = os.path.join(output_dir, 'graphics')
    os.makedirs(category_path, exist_ok=True)
    filepath = os.path.join(category_path, f"{base_name}.{ext}")
    count = 1
    while os.path.exists(filepath):
        filepath = os.path.join(category_path, f"{base_name}_{count}.{ext}")
        count += 1
    with open(filepath, "wb") as f: f.write(data)
    return filepath

# --- Specialized Carving Functions ---

def _carve_pcx(mm: mmap.mmap, report: List, found: set, out: str):
    """Carves PCX files by performing multi-point header validation and calculating the exact file size."""
    for match in re.finditer(b'\x0a', mm):
        pos = match.start()
        if pos in found or pos + 128 > len(mm): continue
        try:
            header = mm[pos:pos+128]
            version, encoding = header[1], header[2]
            xmin, ymin, xmax, ymax = struct.unpack('<HHHH', header[4:12])
            num_planes = header[65]
            bytes_per_line = struct.unpack('<H', header[66:68])[0]
            width = xmax - xmin + 1
            if not (version in [0, 2, 3, 4, 5] and encoding == 1 and xmin <= xmax and ymin <= ymax and num_planes in [1, 3, 4] and bytes_per_line >= width):
                continue
            height = ymax - ymin + 1
            calculated_size = 128 + (num_planes * bytes_per_line * height)
            if not (128 < calculated_size < 25 * 1024 * 1024): continue
            if pos + calculated_size <= len(mm):
                data = mm[pos:pos+calculated_size]
                if data[0] != 0x0A: continue
                filepath = _save_file(out, f"pcx_{pos}", "pcx", data)
                if filepath:
                    report.append({"filename": os.path.basename(filepath), "type": "PCX Image", "size_bytes": len(data), "details": f"Found at offset {pos}"})
                    for i in range(pos, pos + calculated_size): found.add(i)
        except (struct.error, IndexError): continue

def _carve_by_footer(mm, report, found, out, ext, sig):
    """Carves files with a reliable header and footer (JPG, PNG, GIF)."""
    headers = sig['header'] if isinstance(sig['header'], tuple) else (sig['header'],)
    for header in headers:
        for match in re.finditer(re.escape(header), mm):
            pos = match.start()
            if pos in found: continue
            search_pos = pos + len(header)
            end_pos = -1
            # Uses format-specific logic to find the correct end-of-file marker.
            if ext == 'png':
                temp_end = mm.find(b'IEND', search_pos)
                if temp_end != -1: end_pos = temp_end + 8
            else:
                temp_end = mm.find(sig['footer'], search_pos)
                if temp_end != -1: end_pos = temp_end + len(sig['footer'])

            if end_pos != -1:
                data = mm[pos:end_pos]
                if sig['validator'](data):
                    filepath = _save_file(out, f"{ext}_{pos}", ext, data)
                    if filepath:
                        report.append({"filename": os.path.basename(filepath), "type": f"{ext.upper()} Image", "size_bytes": len(data), "details": f"Found at offset {pos}"})
                        for i in range(pos, end_pos): found.add(i)

def _carve_by_size_in_header(mm, report, found, out):
    """Carves BMP files by reading the file size directly from the header."""
    for match in re.finditer(b'BM', mm):
        pos = match.start()
        if pos in found or pos + 54 > len(mm): continue
        try:
            # Performs validation on color depth and compression fields to reduce false positives.
            bits_per_pixel = struct.unpack('<H', mm[pos+28:pos+30])[0]
            compression = struct.unpack('<I', mm[pos+30:pos+34])[0]
            if bits_per_pixel not in {1, 4, 8, 16, 24, 32} or compression not in {0, 1, 2, 3}:
                continue
            size = struct.unpack('<I', mm[pos+2:pos+6])[0]
            if 54 < size < 40000000 and pos + size <= len(mm):
                data = mm[pos:pos+size]
                if data.startswith(b'BM') and len(data) == size:
                    filepath = _save_file(out, f"bmp_{pos}", "bmp", data)
                    if filepath:
                        report.append({"filename": os.path.basename(filepath), "type": "BMP Image", "size_bytes": len(data), "details": f"Found at offset {pos}"})
                        for i in range(pos, pos + size): found.add(i)
        except struct.error: continue

def _carve_by_boundary(mm, report, found, out, ext, sig, all_headers):
    """Carves files without a reliable footer (TIF) by carving to the next known file boundary."""
    headers = sig['header'] if isinstance(sig['header'], tuple) else (sig['header'],)
    for header in headers:
        for match in re.finditer(re.escape(header), mm):
            pos = match.start()
            try:
                is_valid = not (pos in found) and sig['validator'](mm, pos)
            except (struct.error, IndexError):
                is_valid = False
            if not is_valid: continue
            next_boundary = len(mm)
            for h_set in all_headers:
                for h in h_set:
                    next_pos = mm.find(h, pos + 4)
                    if next_pos != -1: next_boundary = min(next_boundary, next_pos)
            data = mm[pos:next_boundary]
            filepath = _save_file(out, f"{ext}_{pos}", ext, data)
            if filepath:
                report.append({"filename": os.path.basename(filepath), "type": f"{ext.upper()} Image", "size_bytes": len(data), "details": f"Found at offset {pos}"})
                for i in range(pos, next_boundary): found.add(i)

def carve(input_file_path: str, output_dir_path: str) -> List[Dict]:
   
    def is_valid_jpeg_data(data):
        """A robust validator that checks for common metadata markers within the carved data block."""
        return data.startswith(b'\xff\xd8\xff') and data.endswith(b'\xff\xd9') and (b'JFIF' in data[:100] or b'Exif' in data[:100])
    
    def is_valid_tif_header(mm, pos):
        """A tolerant but safe validator for TIF headers that checks the plausibility of the first data offset."""
        try:
            is_le = mm[pos:pos+2] == b'II'
            offset = struct.unpack('<I' if is_le else '>I', mm[pos+4:pos+8])[0]
            return offset >= 8 and (pos + offset < len(mm))
        except (struct.error, IndexError):
            return False

    signatures = {
        'jpg': {'header': b'\xff\xd8\xff', 'footer': b'\xff\xd9', 'validator': is_valid_jpeg_data},
        'png': {'header': b'\x89PNG\r\n\x1a\n', 'footer': b'IEND', 'validator': lambda d: True},
        'gif': {'header': (b'GIF87a', b'GIF89a'), 'footer': b'\x00\x3b', 'validator': lambda d: True},
        'tif': {'header': (b'II\x2a\x00', b'MM\x00\x2a'), 'validator': is_valid_tif_header},
    }
    all_headers = [v['header'] if isinstance(v['header'], tuple) else (v['header'],) for v in signatures.values()]
    report, found_positions = [], set()
    try:
        with open(input_file_path, 'rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
            # Runs the most specific and reliable carvers first.
            _carve_by_size_in_header(mm, report, found_positions, output_dir_path)
            _carve_pcx(mm, report, found_positions, output_dir_path)
            # Runs carvers for files with reliable footers.
            _carve_by_footer(mm, report, found_positions, output_dir_path, 'jpg', signatures['jpg'])
            _carve_by_footer(mm, report, found_positions, output_dir_path, 'png', signatures['png'])
            _carve_by_footer(mm, report, found_positions, output_dir_path, 'gif', signatures['gif'])
            # Runs the boundary-based carver for TIF last.
            _carve_by_boundary(mm, report, found_positions, output_dir_path, 'tif', signatures['tif'], all_headers)
    except Exception as e:
        return [{"error": f"Graphics carver failed: {e}"}]
    return report
