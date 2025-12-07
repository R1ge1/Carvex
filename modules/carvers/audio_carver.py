import os
import mmap
import struct
import re
from typing import List, Dict

class _AudioCarver:
    """A dedicated class to handle the logic for carving various audio file formats."""
    def __init__(self, mm: mmap.mmap, output_dir: str):
        self.mm = mm
        self.output_dir = output_dir
        self.report = []
        self.found = set()
        self.all_headers = [
            b'RIFF', # WAV
            b'ID3', # MP3
            b'\x2e\x73\x6e\x64', # AU
            b'\x30\x26\xb2\x75\x8e\x66\xcf\x11\xa6\xd9\x00\xaa\x00\x62\xce\x6c' # WMA
        ]
        os.makedirs(os.path.join(self.output_dir, 'audio'), exist_ok=True)

    def carve(self) -> List[Dict]:
        """Runs all specialized audio carving methods in a prioritized order."""
        self._carve_wav()
        self._carve_wma()
        self._carve_au()
        self._carve_mp3()
        return self.report

    def _find_next_boundary(self, pos: int) -> int:
        """Finds the start of the next known audio header to define a file's end boundary."""
        next_pos = -1
        for header in self.all_headers:
            found = self.mm.find(header, pos + 1)
            if found != -1 and (next_pos == -1 or found < next_pos):
                next_pos = found
        return next_pos if next_pos != -1 else len(self.mm)

    def _save_file(self, base_name: str, ext: str, data: bytes) -> str:
        """Saves carved data to a dedicated 'audio' subdirectory, avoiding filename conflicts."""
        try:
            category_path = os.path.join(self.output_dir, 'audio')
            filepath = os.path.join(category_path, f"{base_name}.{ext}")
            count = 1
            while os.path.exists(filepath):
                filepath = os.path.join(category_path, f"{base_name}_{count}.{ext}")
                count += 1
            with open(filepath, "wb") as f: f.write(data)
            return filepath
        except IOError as e:
            print(f"Error saving file {base_name}: {e}")
            return None
    
    def _fix_wav_size(self, data: bytearray) -> bytearray:
        """Corrects the file size fields in a WAV header to match the actual carved data size."""
        if len(data) >= 8: data[4:8] = struct.pack('<I', len(data) - 8)
        data_pos = data.find(b"data")
        if data_pos != -1 and data_pos + 8 <= len(data):
            data_size = len(data) - (data_pos + 8)
            data[data_pos+4:data_pos+8] = struct.pack('<I', data_size)
        return data

    def _carve_wav(self):
        """Carves WAV files by reading the file size declared in the RIFF header."""
        pos = 0
        while True:
            pos = self.mm.find(b'RIFF', pos)
            if pos == -1: break
            if pos in self.found or pos + 12 > len(self.mm): pos += 1; continue
            if self.mm[pos+8:pos+12] == b'WAVE':
                try:
                    size = struct.unpack('<I', self.mm[pos+4:pos+8])[0]
                    end_pos = pos + 8 + size
                    if end_pos > len(self.mm):
                        data_chunk_pos = self.mm.find(b'data', pos)
                        if data_chunk_pos != -1 and data_chunk_pos + 8 < len(self.mm):
                            data_size = struct.unpack('<I', self.mm[data_chunk_pos+4:data_chunk_pos+8])[0]
                            end_pos = data_chunk_pos + 8 + data_size
                    end_pos = min(end_pos, len(self.mm))
                    data = self.mm[pos:end_pos]
                    fixed_data = self._fix_wav_size(bytearray(data))
                    filepath = self._save_file(f"wav_{pos}", "wav", fixed_data)
                    if filepath:
                        self.report.append({"filename": os.path.basename(filepath), "type": "WAV Audio", "size_bytes": len(fixed_data), "details": f"Found at offset {pos}"})
                        self.found.add(pos)
                except (struct.error, IndexError): pass
            pos += 1
            
    def _carve_wma(self):
        """Carves WMA (ASF) files by reading the 64-bit file size from the header."""
        wma_header = b'\x30\x26\xb2\x75\x8e\x66\xcf\x11\xa6\xd9\x00\xaa\x00\x62\xce\x6c'
        for match in re.finditer(re.escape(wma_header), self.mm):
            pos = match.start()
            if pos in self.found or pos + 32 > len(self.mm): continue
            try:
                total_size = struct.unpack('<Q', self.mm[pos+24:pos+32])[0]
                # A sanity check to ensure the declared size is plausible.
                if not (32 < total_size < 50 * 1024 * 1024): continue
                if pos + total_size <= len(self.mm):
                    data = self.mm[pos:pos+total_size]
                    filepath = self._save_file(f"wma_{pos}", "wma", data)
                    if filepath:
                        self.report.append({"filename": os.path.basename(filepath), "type": "WMA Audio", "size_bytes": len(data), "details": f"Found at offset {pos}"})
                        for i in range(pos, pos + int(total_size)): self.found.add(i)
            except (struct.error, IndexError): continue
            
    def _carve_au(self):
        """Carves AU files by reading the data size and header offset from the header."""
        for match in re.finditer(b'\x2e\x73\x6e\x64', self.mm):
            pos = match.start()
            if pos in self.found or pos + 24 > len(self.mm): continue
            try:
                data_size = struct.unpack('>I', self.mm[pos+4:pos+8])[0]
                data_offset = struct.unpack('>I', self.mm[pos+8:pos+12])[0] # Header size
                # Handles files where size is unknown (0xFFFFFFFF) by carving to the next boundary.
                if data_size == 0xFFFFFFFF:
                    end_pos = self._find_next_boundary(pos)
                else:
                    total_size = data_offset + data_size
                    end_pos = pos + total_size
                if end_pos > pos and end_pos <= len(self.mm):
                    data = self.mm[pos:end_pos]
                    filepath = self._save_file(f"au_{pos}", "au", data)
                    if filepath:
                        self.report.append({"filename": os.path.basename(filepath), "type": "AU Audio", "size_bytes": len(data), "details": f"Found at offset {pos}"})
                        self.found.add(pos)
            except (struct.error, IndexError): continue
            
    def _carve_mp3(self):
        """
        Carves MP3s from a reliable ID3 header to the next known file boundary,
        avoiding false positives from generic MP3 frame markers.
        """
        for match in re.finditer(b'ID3', self.mm):
            pos = match.start()
            if pos in self.found:
                continue

            end_pos = self._find_next_boundary(pos)
            
            if end_pos - pos > 2048: # At least 2KB
                data = self.mm[pos:end_pos]
                filepath = self._save_file(f"mp3_{pos}", "mp3", data)
                if filepath:
                    self.report.append({
                        "filename": os.path.basename(filepath),
                        "type": "MP3 Audio",
                        "size_bytes": len(data),
                        "details": f"Found at offset {pos}"
                    })
                    # Marks the entire carved data block as found to prevent re-carving.
                    for i in range(pos, end_pos): self.found.add(i)

def carve(input_file_path: str, output_dir_path: str) -> List[Dict]:
    """Public interface for the audio carving module that follows the team's 'contract'."""
    try:
        with open(input_file_path, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
            carver = _AudioCarver(mm, output_dir_path)
            return carver.carve()
    except Exception as e:
        return [{"error": f"Audio carver failed: {e}"}]
