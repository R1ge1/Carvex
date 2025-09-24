import os
import re
from concurrent.futures import ThreadPoolExecutor
from tqdm import tqdm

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

def is_valid_jpeg(data):
    """Strict JPEG validation"""
    if not (data.startswith(b'\xff\xd8') and data.endswith(b'\xff\xd9')):
        return False
    
    # Check for JFIF or Exif markers
    if len(data) > 20:
        return (b'JFIF' in data[6:20]) or (b'Exif' in data[6:20])
    return False

def is_valid_pcx(data):
    """More flexible PCX validation that handles real-world cases"""
    if len(data) < 128:
        return False
    
    try:
        # Basic header checks
        valid = (
            data[0] == 0x0A and  # Manufacturer
            data[1] in {0,1,2,3,4,5} and  # Version
            data[2] in {0,1} and  # Encoding
            data[3] in {1,2,4,8,24} and  # Expanded bits per pixel
            int.from_bytes(data[8:10], 'little') > 0 and  # Width
            int.from_bytes(data[10:12], 'little') > 0  # Height
        )
        
        # Calculate expected file size
        if valid:
            width = int.from_bytes(data[8:10], 'little')
            height = int.from_bytes(data[10:12], 'little')
            planes = data[65]
            bpp = data[3]
            
            # Different calculation for different versions
            if data[1] in {0,2}:  # Older versions
                expected_size = 128 + ((width * bpp + 7) // 8) * height
            else:  # Newer versions
                expected_size = 128 + width * height * planes * (bpp // 8)
                
            # Verify we have enough data
            return len(data) >= expected_size
        return False
    except:
        return False

def carve_by_signature(input_file, output_dir):
    """Enhanced carving with strict validation and size checks"""
    # Validate inputs
    if not os.path.isfile(input_file):
        raise FileNotFoundError(f"Input file not found: {input_file}")
    if os.path.getsize(input_file) == 0:
        raise ValueError("Input file is empty")

    # Extended signature database with strict validation
    signatures = {
        'jpg': {
            'header': (b'\xff\xd8\xff\xe0', b'\xff\xd8\xff\xe1'),
            'footer': b'\xff\xd9',
            'validator': is_valid_jpeg,
            'min_size': 1024,
            'max_size': 50*1024*1024  # 50MB max
        },
        'png': {
            'header': b'\x89PNG\r\n\x1a\n',
            'footer': b'IEND\xaeB`\x82',
            'validator': lambda d: True,
            'min_size': 67,
            'max_size': 50*1024*1024
        },
        'bmp': {
            'header': b'BM',
            'footer': None,
            'validator': lambda d: len(d) > 54 and d.startswith(b'BM'),
            'min_size': 54,
            'max_size': 100*1024*1024
        },
        'gif': {
            'header': (b'GIF87a', b'GIF89a'),
            'footer': b'\x00\x3b',
            'validator': lambda d: d.startswith((b'GIF87a', b'GIF89a')),
            'min_size': 35,
            'max_size': 10*1024*1024
        },
        'tif': {
            'header': (b'\x49\x49\x2a\x00', b'\x4d\x4d\x00\x2a'),
            'footer': None,
            'validator': lambda d: True,
            'min_size': 100,
            'max_size': 100*1024*1024
        },
        'pcx': {
            'header': b'\x0a',
            'footer': None,
            'validator': is_valid_pcx,
            'min_size': 128,
            'max_size': 10*1024*1024,
            'require_full_header': True
        }
    }

    try:
        with open(input_file, 'rb') as f:
            data = f.read()
    except IOError as e:
        raise IOError(f"Failed to read input file: {e}")

    os.makedirs(output_dir, exist_ok=True)
    report = []
    
    for file_type, sig in signatures.items():
        header = sig['header']
        footer = sig['footer']
        validator = sig['validator']
        min_size = sig['min_size']
        max_size = sig.get('max_size', float('inf'))
        count = 0
        
        headers = header if isinstance(header, tuple) else (header,)
        
        for hdr in headers:
            start = 0
            while True:
                start = data.find(hdr, start)
                if start == -1:
                    break
                    
                # Special handling for PCX with full header check
                if file_type == 'pcx' and sig.get('require_full_header'):
                    if start + 128 > len(data):
                        start += 1
                        continue
                    if not is_valid_pcx(data[start:start+128]):
                        start += 1
                        continue
                
                end_pos = data.find(footer, start + len(hdr)) if footer else len(data)
                if end_pos == -1 and footer:
                    break
                
                end_pos = end_pos + len(footer) if footer else len(data)
                carved_data = data[start:end_pos]
                
                # Size validation
                if not (min_size <= len(carved_data) <= max_size):
                    start += 1
                    continue
                
                if validator(carved_data):
                    try:
                        filename = f"{file_type}_{count}.{file_type}"
                        output_path = os.path.join(output_dir, filename)
                        with open(output_path, 'wb') as out:
                            out.write(carved_data)
                        report.append(
                            f"{file_type.upper()} found at offset {start}-{end_pos} "
                            f"({len(carved_data)} bytes) -> {filename}"
                        )
                        count += 1
                    except IOError as e:
                        report.append(f"Failed to save {file_type} at {start}: {str(e)}")
                
                start = end_pos if end_pos != -1 else start + 1
    
    return report