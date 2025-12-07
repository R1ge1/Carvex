import os
import re
import mmap
import struct
from typing import List, Dict, Tuple

class AdvancedVideoCarver:
    def __init__(self, output_dir):
        self.output_dir = output_dir
        self.videos_path = os.path.join(output_dir, 'advanced_videos')
        os.makedirs(self.videos_path, exist_ok=True)
        self.processed_offsets = set()

    def _save_file(self, data: bytes, ext: str, offset: int, note: str) -> bool:
        """Saves video file if meaningful."""
        # Videos are usually large. Ignore tiny fragments < 1KB unless specifically header-heavy
        if len(data) < 1024: 
            return False

        filename = f"{offset}_{note}.{ext}"
        filepath = os.path.join(self.videos_path, filename)
        
        try:
            with open(filepath, "wb") as f:
                f.write(data)
            return True
        except OSError:
            return False

    def run(self, input_file: str) -> List[Dict]:
        report = []
        if not os.path.exists(input_file):
            return [{"error": "Input file not found."}]

        try:
            with open(input_file, "rb") as f:
                with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
                    
                    # --- Step 1: Global Header Scan ---
                    # We map every potential start.
                    headers: List[Dict] = []

                    # 1. MP4 / MOV ('ftyp' at offset 4)
                    # We search for 'ftyp', then check 4 bytes back for size to find true start.
                    for m in re.finditer(b'ftyp', mm):
                        # The signature 'ftyp' starts at offset 4. 
                        # The file actually starts 4 bytes earlier (Size).
                        start = m.start() - 4
                        if start >= 0:
                            # Check if MOV or MP4 based on brand
                            brand = mm[m.start()+4 : m.start()+8]
                            vtype = 'mov' if brand in [b'qt  ', b'moov'] else 'mp4'
                            headers.append({'pos': start, 'type': vtype})

                    # 2. AVI (RIFF....AVI )
                    for m in re.finditer(b'RIFF', mm):
                        if mm[m.start()+8 : m.start()+12] == b'AVI ':
                            headers.append({'pos': m.start(), 'type': 'avi'})

                    # 3. WMV (GUID)
                    wmv_guid = b'\x30\x26\xb2\x75\x8e\x66\xcf\x11'
                    for m in re.finditer(re.escape(wmv_guid), mm):
                        headers.append({'pos': m.start(), 'type': 'wmv'})

                    # 4. FLV (FLV + Ver)
                    for m in re.finditer(b'FLV\x01', mm):
                        headers.append({'pos': m.start(), 'type': 'flv'})

                    # 5. MPG (Start Code)
                    for m in re.finditer(b'\x00\x00\x01\xba', mm):
                        headers.append({'pos': m.start(), 'type': 'mpg'})

                    # Sort headers by position
                    headers.sort(key=lambda x: x['pos'])

                    # --- Step 2: Interval Carving ---
                    file_len = len(mm)
                    
                    for i in range(len(headers)):
                        h = headers[i]
                        start = h['pos']
                        ftype = h['type']

                        # Duplicate Check
                        if start in self.processed_offsets: continue
                        self.processed_offsets.add(start)

                        # Determine End
                        # Default: End at the start of the NEXT header
                        if i + 1 < len(headers):
                            end = headers[i+1]['pos']
                        else:
                            end = file_len

                        # --- Refinements for File Boundaries ---

                        # Cap Max Size (videos are big, but 2GB is a safe sanity limit for fragments)
                        MAX_SIZE = 2 * 1024 * 1024 * 1024
                        if (end - start) > MAX_SIZE:
                            end = start + MAX_SIZE

                        # MPG Footer Search
                        # MPG has a distinct end code. If found, use it to trim garbage.
                        if ftype == 'mpg':
                            footer = mm.find(b'\x00\x00\x01\xb9', start, end)
                            if footer != -1:
                                end = footer + 4

                        # Extract
                        chunk = mm[start:end]
                        
                        # Save (No Validation = L3 Success)
                        if self._save_file(chunk, ftype, start, "interval_carve"):
                            report.append({
                                "filename": f"{start}_interval_carve.{ftype}",
                                "type": ftype.upper(),
                                "size": len(chunk),
                                "details": "Header-to-Header"
                            })

        except Exception as e:
            return [{"error": f"Advanced Video Carving failed: {str(e)}"}]
        
        return report

# --- Adapter Function ---
def carve_advanced(input_path: str, output_path: str) -> List[Dict]:
    if not os.path.exists(input_path): return [{"error": "File not found"}]
    carver = AdvancedVideoCarver(output_path)
    return carver.run(input_path)