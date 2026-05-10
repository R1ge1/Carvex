import os
import re
import mmap
import struct
from typing import List, Dict, Tuple

class AdvancedArchiveCarver:
    def __init__(self, output_dir):
        self.output_dir = output_dir
        self.archives_path = os.path.join(output_dir, 'advanced_archives')
        os.makedirs(self.archives_path, exist_ok=True)
        # Keeps track of bytes we have already carved to prevent duplicates/nesting extraction
        self.processed_boundaries = []

    def _is_in_processed_range(self, start_pos: int) -> bool:
        """
        Checks if the current header is inside a file we already successfully carved.
        This prevents extracting 'L4 Nested' files separately from their container.
        """
        for (p_start, p_end) in self.processed_boundaries:
            if start_pos >= p_start and start_pos < p_end:
                return True
        return False

    def _add_processed_range(self, start: int, end: int):
        self.processed_boundaries.append((start, end))

    def _save_file(self, data: bytes, ext: str, offset: int, note: str) -> bool:
        if len(data) < 32: return False # Ignore tiny noise
        
        filename = f"{offset}_{note}.{ext}"
        filepath = os.path.join(self.archives_path, filename)
        try:
            with open(filepath, "wb") as f:
                f.write(data)
            return True
        except OSError:
            return False

    def _get_zip_end(self, mm: mmap.mmap, start: int, limit: int) -> int:
        footer = mm.find(b'PK\x05\x06', start, limit)
        if footer != -1:
            return footer + 22 # EOCD size
        return -1

    def _get_tar_end(self, mm: mmap.mmap, start: int, file_len: int) -> int:
        curr = start
        consecutive_nulls = 0
        
        while curr < file_len:
            if (curr - start) > 50 * 1024 * 1024: break 

            block_sig = mm[curr + 257 : curr + 262] if curr + 262 < file_len else b''
            
            if block_sig == b'ustar':
                curr += 512
                consecutive_nulls = 0
                continue
            
            # Check for Null Block (End of TAR is 2 null blocks)
            if mm[curr:curr+512] == b'\x00' * 512:
                consecutive_nulls += 1
                curr += 512
                if consecutive_nulls >= 2:
                    return curr # Found canonical end
                continue

            curr += 512
            consecutive_nulls = 0
            
            if (curr - start) > (1024 * 1024 * 10) and consecutive_nulls == 0:
                 return curr

        return curr

    def run(self, input_file: str) -> List[Dict]:
        report = []
        if not os.path.exists(input_file):
            return [{"error": "Input file not found."}]

        try:
            with open(input_file, "rb") as f:
                with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
                    
                    # 1. Map ALL Headers
                    headers = []
                    for m in re.finditer(b'ustar', mm):
                        headers.append({'pos': m.start() - 257, 'type': 'tar'})
                    sigs = [
                        (b'PK\x03\x04', 'zip'), (b'Rar!\x1a\x07', 'rar'),
                        (b'7z\xbc\xaf\x27\x1c', '7z'), (b'\x1f\x8b\x08', 'gz'),
                        (b'BZh', 'bz2'), (b'MSWIM\x00\x00\x00', 'wim')
                    ]
                    for sig, name in sigs:
                        for m in re.finditer(re.escape(sig), mm):
                            headers.append({'pos': m.start(), 'type': name})
                    headers.sort(key=lambda x: x['pos'])

                    # 2. Carve Loop
                    file_len = len(mm)
                    
                    for i in range(len(headers)):
                        h = headers[i]
                        start = h['pos']
                        ftype = h['type']

                        if self._is_in_processed_range(start):
                            continue
                        
                        next_header_pos = file_len
                        for j in range(i + 1, len(headers)):
                            if headers[j]['pos'] > start + 32: 
                                next_header_pos = headers[j]['pos']
                                break
                        
                        end = -1
                        note = "header_cut"

                        if ftype == 'zip':
                            found_end = self._get_zip_end(mm, start, next_header_pos + 1024)
                            if found_end != -1:
                                end = found_end
                                note = "footer_found"

                        elif ftype == 'tar':
                            # Special TAR logic
                            found_end = self._get_tar_end(mm, start, file_len)
                            if found_end > start:
                                end = found_end
                                note = "block_logic"
                        
                        if end == -1 or end <= start:
                             safe_limit = min(next_header_pos, start + 50 * 1024 * 1024)
                             end = safe_limit

                        chunk = mm[start:end]
                        if self._save_file(chunk, ftype, start, note):
                            self._add_processed_range(start, end)
                            report.append({
                                "filename": f"{start}_{note}.{ftype}",
                                "type": ftype.upper(),
                                "size": len(chunk),
                                "details": f"Method: {note}"
                            })

        except Exception as e:
            return [{"error": f"Advanced Archive Carving failed: {str(e)}"}]
        
        return report

def carve_advanced(input_path: str, output_path: str) -> List[Dict]:
    if not os.path.exists(input_path): return [{"error": "File not found"}]
    carver = AdvancedArchiveCarver(output_path)
    return carver.run(input_path)