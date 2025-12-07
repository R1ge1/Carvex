import os
import re
import mmap
import struct
from typing import List, Dict

class AdvancedGraphicCarver:
    def __init__(self, output_dir):
        self.output_dir = output_dir
        self.graphics_path = os.path.join(output_dir, 'advanced_graphics')
        os.makedirs(self.graphics_path, exist_ok=True)
        self.processed_signatures = set()

    def _save_file(self, data: bytes, ext: str, offset: int, note: str) -> bool:
        if len(data) < 512: return False 
        sig = (offset, len(data))
        if sig in self.processed_signatures: return False

        filename = f"{offset}_{note}.{ext}"
        filepath = os.path.join(self.graphics_path, filename)
        try:
            with open(filepath, "wb") as f: f.write(data)
            self.processed_signatures.add(sig)
            return True
        except OSError: return False

    def _is_valid_bmp(self, mm: mmap.mmap, pos: int) -> int:
        if pos + 54 > len(mm): return -1
        try:
            if mm[pos:pos+2] != b'BM': return -1
            size = struct.unpack('<I', mm[pos+2:pos+6])[0]
            if not (54 < size < 100 * 1024 * 1024): return -1
            # Check reserved bytes
            if mm[pos+6:pos+10] != b'\x00\x00\x00\x00': return -1
            return size
        except: return -1

    def _is_valid_jpg(self, mm: mmap.mmap, pos: int) -> bool:
        # Strict: Must be FF D8 FF
        return pos + 3 < len(mm) and mm[pos+2] == 0xFF

    def run(self, input_file: str) -> List[Dict]:
        report = []
        if not os.path.exists(input_file): return [{"error": "Input file not found."}]

        try:
            with open(input_file, "rb") as f:
                with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
                    headers = []

                    # STRICT JPG
                    for m in re.finditer(b'\xff\xd8', mm):
                        if self._is_valid_jpg(mm, m.start()):
                            headers.append({'pos': m.start(), 'type': 'jpg'})
                    
                    # STRICT BMP
                    for m in re.finditer(b'BM', mm):
                        size = self._is_valid_bmp(mm, m.start())
                        if size > 0: headers.append({'pos': m.start(), 'type': 'bmp', 'fixed': size})

                    # PNG / GIF
                    for m in re.finditer(b'\x89PNG\r\n\x1a\n', mm): headers.append({'pos': m.start(), 'type': 'png'})
                    for m in re.finditer(b'GIF8[79]a', mm): headers.append({'pos': m.start(), 'type': 'gif'})
                    
                    headers.sort(key=lambda x: x['pos'])

                    for i in range(len(headers)):
                        h = headers[i]
                        start = h['pos']
                        ftype = h['type']

                        if 'fixed' in h:
                            end = start + h['fixed']
                            data = mm[start:end]
                            if self._save_file(data, ftype, start, "header"):
                                report.append({"filename": f"{start}.{ftype}", "type": ftype.upper(), "size": len(data), "details": "Strict Header"})
                            continue

                        # Interval Logic
                        next_pos = len(mm)
                        for j in range(i+1, len(headers)):
                            if headers[j]['pos'] > start + 50: 
                                next_pos = headers[j]['pos']
                                break
                        
                        end = -1
                        if ftype == 'jpg':
                            footer = mm.find(b'\xff\xd9', start, min(start+50*1024*1024, next_pos+5000))
                            if footer != -1: end = footer + 2
                        
                        if end == -1: end = min(next_pos, start + 50*1024*1024)

                        data = mm[start:end]
                        if self._save_file(data, ftype, start, "interval"):
                            report.append({"filename": f"{start}.{ftype}", "type": ftype.upper(), "size": len(data), "details": "Interval"})

        except Exception as e: return [{"error": str(e)}]
        return report

def carve_advanced(input_path: str, output_path: str) -> List[Dict]:
    if not os.path.exists(input_path): return [{"error": "File not found"}]
    carver = AdvancedGraphicCarver(output_path)
    return carver.run(input_path)