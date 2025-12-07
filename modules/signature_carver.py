import os
import re
from concurrent.futures import ThreadPoolExecutor
from tqdm import tqdm

# IMPORTANT: Ensure this import path is correct for your structure
from .signatures import FILE_SIGNATURES 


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


def carve_by_signature(input_file, base_output_dir, input_data=None):
    """
    Enhanced carving with strict validation and size checks. 
    Handles L0 (Non-Fragmented) and L1 (Sequentially Fragmented).
    
    input_data is optional and used for L4 Recursive Carving.
    """
    # --- Data Loading Logic for L0/L1/L4 ---
    if input_data is not None:
        data = input_data
    else:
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
                
                # --- L1 Logic: Determine the end position (end_pos) ---
                
                # 1. Attempt to find the footer (L0 Carving)
                end_pos_footer = -1
                if footer:
                    end_pos_footer = data.find(footer, start + len(hdr))
                    if end_pos_footer != -1:
                        end_pos_footer += len(footer) # Footer found, boundary is clean

                # 2. Determine end position using the best available heuristic:
                if end_pos_footer != -1:
                    # L0 Case: Found a clean footer
                    end_pos = end_pos_footer
                else:
                    # L1 Case: Footer missing (fragmented) or file has no footer.
                    # We carve up to the maximum expected size (relying on validator to confirm completion).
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
                    is_valid = validator(carved_data, file_type)
                else:
                    # PDF, DOC, XLS, PPT, and Graphics files are validated here for L1
                    is_valid = validator(carved_data)


                if is_valid:
                    try:
                        filename = f"{file_type}_{count}.{file_type}"
                        
                        # --- Use the type_output_dir ---
                        # If carving recursively (L4), save to the current base_output_dir
                        final_output_dir = type_output_dir if input_data is None else base_output_dir
                        output_path = os.path.join(final_output_dir, filename) 
                        
                        with open(output_path, 'wb') as out:
                            out.write(carved_data)
                            
                        # Report logic for L0/L1
                        level = "L0" if end_pos_footer != -1 else "L1 (Sequential)"
                        report.append(
                            f"[{level}] {file_type.upper()} found at offset {start}-{end_pos} "
                            f"({len(carved_data)} bytes) -> {os.path.join(os.path.basename(final_output_dir), filename)}"
                        )
                        count += 1
                    except IOError as e:
                        report.append(f"Failed to save {file_type} at {start}: {str(e)}")
                
                # --- Update start position for the next search ---
                # We skip the entire carved block if a footer was found or if it's a known non-overlapping type (like PDF)
                if file_type in ['pdf', 'docx', 'xlsx', 'pptx'] or end_pos_footer != -1:
                    start = end_pos
                else:
                    # BMP, TIF, and Legacy DOC/XLS/PPT are scanned byte-by-byte for overlap potential.
                    start += 1
    
    return report