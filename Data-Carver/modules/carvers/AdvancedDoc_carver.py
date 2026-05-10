import os
import re
import mmap
import struct
import zipfile
import io
from typing import List, Dict, Optional

MAX_FILE_SIZE = 100 * 1024 * 1024  
CHUNK_SIZE = 4096

class AdvancedCarver:
    def __init__(self, output_dir):
        self.output_dir = output_dir
        self.documents_path = os.path.join(output_dir, 'advanced_documents')
        os.makedirs(self.documents_path, exist_ok=True)

    def _save_file(self, data: bytes, ext: str, offset: int, category: str) -> str:
        """Saves file with a naming convention that indicates origin."""
        filename = f"{offset}_{category}.{ext}"
        filepath = os.path.join(self.documents_path, filename)
        
        if not os.path.exists(filepath):
            with open(filepath, "wb") as f:
                f.write(data)
        return filename

    def validate_ooxml(self, data: bytes) -> Optional[str]:
        """
        Attempts to open the byte stream as a ZIP. 
        Detects Corrupted (L3) and Valid OOXML.
        """
        try:
            with io.BytesIO(data) as f:
                if not zipfile.is_zipfile(f):
                    return None
                with zipfile.ZipFile(f) as zf:
                    # Check for required XMLs to determine type
                    file_list = zf.namelist()
                    if 'word/document.xml' in file_list: return 'docx'
                    if 'xl/workbook.xml' in file_list: return 'xlsx'
                    if 'ppt/presentation.xml' in file_list: return 'pptx'
        except zipfile.BadZipFile:
            return None # L3: Missing fragments make it invalid
        except Exception:
            return None
        return None

    def carve_ooxml_aggressive(self, mm: mmap.mmap, report: List):
        """
        Handles L4 (Nested) and L3 (Missing/Corrupt).
        Does NOT skip previously found regions, allowing for extraction of nested files.
        """
        header = b'PK\x03\x04'
        eocd = b'\x50\x4b\x05\x06' 

        headers = [m.start() for m in re.finditer(re.escape(header), mm)]
        
        footers = [m.start() for m in re.finditer(re.escape(eocd), mm)]

        print(f"DEBUG: Found {len(headers)} PK headers and {len(footers)} PK footers.")

        for h_pos in headers:
            
            valid_file_found = False
            
            relevant_footers = [f for f in footers if f > h_pos and (f - h_pos) < MAX_FILE_SIZE]
            
            for f_pos in relevant_footers:
                size = (f_pos + 22) - h_pos
                data = mm[h_pos : h_pos + size]
                
                file_type = self.validate_ooxml(data)
                
                if file_type:
                    fname = self._save_file(data, file_type, h_pos, "nested_ooxml")
                    report.append({
                        "filename": fname,
                        "type": file_type.upper(),
                        "size": size,
                        "note": "Validated via Zip Structure"
                    })
                    valid_file_found = True
                    break # Found the matching footer for this header
            
            if not valid_file_found:
                pass 

    def carve_pdf_object_based(self, mm: mmap.mmap, report: List):
        """
        Scans for PDF structures. Capable of finding PDFs inside other files (L4).
        """
        header = b'%PDF'
        eof = b'%%EOF'
        
        headers = [m.start() for m in re.finditer(re.escape(header), mm)]
        
        for h_pos in headers:
            
            # Extract a large chunk starting from header
            chunk_limit = min(len(mm), h_pos + MAX_FILE_SIZE)
            search_window = mm[h_pos : chunk_limit]
            
            eofs = [m.start() for m in re.finditer(re.escape(eof), search_window)]
            
            if eofs:
                last_eof = eofs[-1]
                size = last_eof + len(eof)
                
                while size < len(search_window) and search_window[size] in [0x0A, 0x0D]:
                    size += 1

                data = search_window[:size]
                
                if len(data) > 100:
                    fname = self._save_file(data, "pdf", h_pos, "nested_pdf")
                    report.append({
                        "filename": fname,
                        "type": "PDF",
                        "size": size,
                        "note": "Header/EOF Match"
                    })

    def carve_ole_streams(self, mm: mmap.mmap, report: List):
        """
        Carves OLE (DOC/XLS/PPT) files. 
        Notes on L2/L5: OLE files are mini-filesystems (FAT). 
        To truly solve L2 fragmentation in OLE, we would need to parse the BAT (Block Allocation Table).
        This heuristic attempts to grab contiguous blocks based on header.
        """
        header = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'
        
        for match in re.finditer(re.escape(header), mm):
            pos = match.start()
            
            try:
                sector_shift = struct.unpack_from('<H', mm, pos + 30)[0]
                if sector_shift not in [9, 12]: # Standard sector sizes 512 or 4096
                    continue 
                
                limit = min(len(mm), pos + MAX_FILE_SIZE)
                
                data_window = mm[pos : pos+2048]
                ext = "ole"
                if b'WordDocument' in data_window: ext = "doc"
                elif b'Workbook' in data_window: ext = "xls"
                elif b'PowerPoint' in data_window: ext = "ppt"
                
                save_size = min(len(mm) - pos, 5 * 1024 * 1024) 
                data = mm[pos : pos + save_size]
                
                fname = self._save_file(data, ext, pos, "ole_heuristic")
                report.append({
                    "filename": fname,
                    "type": f"OLE ({ext.upper()})",
                    "size": save_size,
                    "note": "Heuristic OLE Carve"
                })

            except Exception:
                continue

def carve_advanced(input_file_path: str, output_dir_path: str) -> List[Dict]:
    carver = AdvancedCarver(output_dir_path)
    report = []

    try:
        with open(input_file_path, 'rb') as f:
            with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
                
                carver.carve_ooxml_aggressive(mm, report)
                
                carver.carve_pdf_object_based(mm, report)
                
                carver.carve_ole_streams(mm, report)

    except Exception as e:
        return [{"error": f"Advanced carving failed: {str(e)}"}]
    
    return report