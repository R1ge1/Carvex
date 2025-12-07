import os
import re
import mmap
from typing import List, Dict

def is_valid_pdf(data):
    """Validates a data chunk as a potential PDF file."""
    return data.startswith(b'%PDF') and len(data) > 100

def is_valid_ooxml(data, file_type):
    """
    Performs multi-point validation for modern OOXML files (DOCX, XLSX, PPTX)
    by checking for the ZIP header and essential internal XML file paths.
    """
    if not data.startswith(b'PK\x03\x04'): return False
    if len(data) < 4 * 1024: return False
    if b'[Content_Types].xml' not in data[:8192]: return False
    
    # Confirms the file type by checking for the main content file.
    if file_type == 'docx' and b'word/document.xml' in data: return True
    if file_type == 'xlsx' and b'xl/workbook.xml' in data: return True
    if file_type == 'pptx' and b'ppt/presentation.xml' in data: return True
    return False

def _save_file(output_dir: str, base_name: str, ext: str, data: bytes) -> str:
    """Saves carved data to a dedicated 'documents' subdirectory, avoiding filename conflicts."""
    category_path = os.path.join(output_dir, 'documents')
    os.makedirs(category_path, exist_ok=True)
    filepath = os.path.join(category_path, f"{base_name}.{ext}")
    count = 1
    while os.path.exists(filepath):
        filepath = os.path.join(category_path, f"{base_name}_{count}.{ext}")
        count += 1
    with open(filepath, "wb") as f: f.write(data)
    return filepath

def _find_next_boundary(mm: mmap.mmap, pos: int, all_headers: List[bytes]) -> int:
    """Finds the starting position of the next known file header to determine a file's end boundary."""
    next_pos = -1
    for header in all_headers:
        found = mm.find(header, pos + 1)
        if found != -1 and (next_pos == -1 or found < next_pos):
            next_pos = found
    return next_pos if next_pos != -1 else len(mm)


def _carve_ooxml(mm: mmap.mmap, report: List, found: set, out: str):
    """Carves modern Office documents (DOCX, XLSX, PPTX) using a reliable header/footer search."""
    header = b'PK\x03\x04'
    footer = b'\x50\x4b\x05\x06' # ZIP End of Central Directory
    for match in re.finditer(re.escape(header), mm):
        pos = match.start()
        if pos in found: continue
        
        end_pos = mm.find(footer, pos + 4)
        if end_pos != -1:
            end_pos += 22 # Standard size of the EOCD record.
            data = mm[pos:end_pos]
            
            # Use the validator to confirm the specific file type.
            file_type = None
            if is_valid_ooxml(data, 'docx'): file_type = 'docx'
            elif is_valid_ooxml(data, 'xlsx'): file_type = 'xlsx'
            elif is_valid_ooxml(data, 'pptx'): file_type = 'pptx'

            if file_type:
                filepath = _save_file(out, f"{file_type}_{pos}", file_type, data)
                if filepath:
                    report.append({"filename": os.path.basename(filepath), "type": f"{file_type.upper()}", "size_bytes": len(data), "details": f"Found at offset {pos}"})
                    for i in range(pos, end_pos): found.add(i)

def _carve_ole(mm: mmap.mmap, report: List, found: set, out: str, all_headers: List[bytes]):
    """Carves older OLE-based documents (DOC, XLS, PPT) from a header to the next file boundary."""
    header = b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1'
    for match in re.finditer(re.escape(header), mm):
        pos = match.start()
        if pos in found: continue
        
        end_pos = _find_next_boundary(mm, pos, all_headers)
        data = mm[pos:end_pos]
        
        # Attempts to identify the specific OLE type by searching for internal strings.
        file_type = "OLE Document"
        ext = "ole"
        if b'WordDocument' in data: file_type, ext = "DOC", "doc"
        elif b'Workbook' in data: file_type, ext = "XLS", "xls"
        elif b'PowerPoint Document' in data: file_type, ext = "PPT", "ppt"

        filepath = _save_file(out, f"{ext}_{pos}", ext, data)
        if filepath:
            report.append({"filename": os.path.basename(filepath), "type": file_type, "size_bytes": len(data), "details": f"Found at offset {pos}"})
            for i in range(pos, end_pos): found.add(i)

def _carve_pdf(mm: mmap.mmap, report: List, found: set, out: str, all_headers: List[bytes]):
    """Carves PDF files using a smart footer search within file boundaries."""
    header = b'%PDF'
    footer = b'%%EOF'
    for match in re.finditer(re.escape(header), mm):
        pos = match.start()
        if pos in found: continue
        
        # Defines a search area and looks for the last '%%EOF' marker within it.
        next_boundary = _find_next_boundary(mm, pos, all_headers)
        end_pos = mm.rfind(footer, pos, next_boundary)
        
        if end_pos != -1:
            end_pos += len(footer)
            while end_pos < len(mm) and mm[end_pos] in [10, 13]:
                end_pos += 1
        else:
            end_pos = next_boundary

        data = mm[pos:end_pos]
        if is_valid_pdf(data):
            filepath = _save_file(out, f"pdf_{pos}", "pdf", data)
            if filepath:
                report.append({"filename": os.path.basename(filepath), "type": "PDF", "size_bytes": len(data), "details": f"Found at offset {pos}"})
                for i in range(pos, end_pos): found.add(i)

def carve(input_file_path: str, output_dir_path: str) -> List[Dict]:
    """
    Main contract function for the document carver. Orchestrates the carving
    of all supported document types.
    """
    all_headers = [b'%PDF', b'PK\x03\x04', b'\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1']
    report, found_positions = [], set()

    try:
        with open(input_file_path, 'rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
            # Runs carvers for formats with reliable sizes/footers first.
            _carve_ooxml(mm, report, found_positions, output_dir_path)
            # Runs carvers that rely on boundaries last.
            _carve_pdf(mm, report, found_positions, output_dir_path, all_headers)
            _carve_ole(mm, report, found_positions, output_dir_path, all_headers)

    except Exception as e:
        return [{"error": f"Document carver failed: {e}"}]
        
    return report
