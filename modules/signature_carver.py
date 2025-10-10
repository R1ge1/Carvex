import os
import re
from concurrent.futures import ThreadPoolExecutor
from tqdm import tqdm

# IMPORTANT: Ensure this import path is correct for your structure
from signatures import FILE_SIGNATURES 


def find_files_by_signature(directory, signature_bytes):
    """Find files by signature with parallel processing"""
    if not os.path.isdir(directory):
        raise ValueError(f"Invalid directory: {directory}")

    matched_files = []
    files_to_scan = []
    
    # Collect all files first for progress tracking
    for root, _, files in os.walk(directory):
        files_to_scan.extend([os.path.join(root, f) for f in files])

    def check_file(path):
        try:
            with open(path, 'rb') as file:
                if file.read(len(signature_bytes)) == signature_bytes:
                    return path
        except IOError:
            return None

    with ThreadPoolExecutor() as executor:
        results = list(tqdm(
            executor.map(check_file, files_to_scan),
            total=len(files_to_scan),
            desc="Scanning files"
        ))
    return [r for r in results if r is not None]


def carve_by_signature(input_file, base_output_dir): 
    """Enhanced carving with strict validation and size checks using an external signature database."""
    # Validate inputs
    if not os.path.isfile(input_file):
        raise FileNotFoundError(f"Input file not found: {input_file}")
    if os.path.getsize(input_file) == 0:
        raise ValueError("Input file is empty")

    try:
        with open(input_file, 'rb') as f:
            data = f.read()
    except IOError as e:
        raise IOError(f"Failed to read input file: {e}")

    os.makedirs(base_output_dir, exist_ok=True)
    report = []
    
    for file_type, sig in FILE_SIGNATURES.items():
        header = sig['header']
        footer = sig['footer']
        validator = sig['validator']
        min_size = sig['min_size']
        max_size = sig.get('max_size', float('inf'))
        count = 0
        
        headers = header if isinstance(header, tuple) else (header,)
        
        # --- Create a subdirectory for the current file type ---
        type_output_dir = os.path.join(base_output_dir, file_type.upper())
        os.makedirs(type_output_dir, exist_ok=True)
        # -----------------------------------------------------------
        
        for hdr in headers:
            start = 0
            while True:
                start = data.find(hdr, start)
                if start == -1:
                    break
                    
                # Special handling for file types with full header check (like PCX)
                if sig.get('require_full_header'):
                    if start + len(hdr) + 120 > len(data): 
                        start += 1
                        continue
                    if not validator(data[start:start + 128]): 
                        start += 1
                        continue
                
                # --- Determine the end position (end_pos) ---
                if footer:
                    # Files with explicit footers (JPG, PNG, GIF, DOCX/XLSX/PPTX)
                    end_pos = data.find(footer, start + len(hdr))
                    if end_pos == -1:
                        # Fall back to max_size heuristic if footer isn't found
                        end_pos = min(start + max_size, len(data))
                    else:
                        end_pos = end_pos + len(footer)
                
                else:
                    # Files without footers (PDF, BMP, TIF) - carve up to max size
                    end_pos = min(start + max_size, len(data))

                # --- Extract and Validate ---
                carved_data = data[start:end_pos]
                
                # Size validation
                if not (min_size <= len(carved_data) <= max_size):
                    start += 1
                    continue
                
                # Logic to handle validators that require the file_type argument (OOXML)
                is_valid = False
                if file_type in ['docx', 'xlsx', 'pptx']:
                    # Call the lambda validator with the extra file_type argument
                    is_valid = validator(carved_data, file_type)
                else:
                    is_valid = validator(carved_data)


                if is_valid:
                    try:
                        filename = f"{file_type}_{count}.{file_type}"
                        
                        # --- Use the type_output_dir ---
                        output_path = os.path.join(type_output_dir, filename) 
                        
                        with open(output_path, 'wb') as out:
                            out.write(carved_data)
                        report.append(
                            f"{file_type.upper()} found at offset {start}-{end_pos} "
                            f"({len(carved_data)} bytes) -> {os.path.join(file_type.upper(), filename)}"
                        )
                        count += 1
                    except IOError as e:
                        report.append(f"Failed to save {file_type} at {start}: {str(e)}")
                
                # --- Update start position for the next search ---
                # Files with a footer (including OOXML) skip the carved block.
                # PDF is manually added to the skip list as it has no footer.
                if file_type == 'pdf' or footer:
                    start = end_pos
                else:
                    # BMP and TIF are scanned byte-by-byte for overlap potential.
                    start += 1
    
    return report