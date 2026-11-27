import os
import re
import mmap
import struct
from typing import List, Dict

def _save_file(output_dir, base_name, ext, data):
    """Saves carved data to 'videos' subdirectory."""
    category_path = os.path.join(output_dir, 'videos')
    os.makedirs(category_path, exist_ok=True)
    filepath = os.path.join(category_path, f"{base_name}.{ext}")
    
    count = 1
    while os.path.exists(filepath):
        filepath = os.path.join(category_path, f"{base_name}_{count}.{ext}")
        count += 1
    
    with open(filepath, "wb") as f:
        f.write(data)
    return filepath

# --- Specific Format Carvers ---

def _carve_avi(mm: mmap.mmap, report: List, found: set, out: str):
    """
    AVI files are RIFF containers. 
    Header: 'RIFF' (4 bytes) + Size (4 bytes, Little Endian) + 'AVI ' (4 bytes).
    Total File Size = Read_Size + 8 bytes.
    """
    for match in re.finditer(b'RIFF', mm):
        pos = match.start()
        if pos in found: continue
        
        # Check for 'AVI ' signature at offset 8
        if pos + 12 > len(mm) or mm[pos+8:pos+12] != b'AVI ':
            continue

        try:
            # RIFF size is at offset 4 (Little Endian 32-bit integer)
            riff_size = struct.unpack('<I', mm[pos+4:pos+8])[0]
            total_size = riff_size + 8
            
            if total_size > 100 * 1024 * 1024: # Sanity check: 100MB limit
                 continue

            if pos + total_size <= len(mm):
                data = mm[pos : pos + total_size]
                _save_and_report(out, "avi", pos, data, report, found)

        except Exception:
            continue

def _carve_wmv(mm: mmap.mmap, report: List, found: set, out: str):
    """
    WMV/ASF files start with a 16-byte GUID.
    File size is a 64-bit integer usually located at offset 40 (Header Object Size)
    or we rely on the Data Object size if the Header size is misleading.
    Standard ASF Header Object usually contains the file size.
    """
    # GUID: 30 26 B2 75 8E 66 CF 11 A6 D9 00 AA 00 62 CE 6C
    guid = b'\x30\x26\xb2\x75\x8e\x66\xcf\x11\xa6\xd9\x00\xaa\x00\x62\xce\x6c'
    
    for match in re.finditer(re.escape(guid), mm):
        pos = match.start()
        if pos in found: continue
        
        try:
            # File size is often at offset 40 (64-bit Little Endian) within the Header Object
            # Note: This might vary slightly based on ASF version, but 40 is standard.
            if pos + 48 > len(mm): continue
            
            file_size = struct.unpack('<Q', mm[pos+40:pos+48])[0]
            
            # Sanity check (Min 1KB, Max 2GB)
            if 1024 < file_size < 2 * 1024 * 1024 * 1024:
                if pos + file_size <= len(mm):
                    data = mm[pos : pos + file_size]
                    _save_and_report(out, "wmv", pos, data, report, found)
        except Exception:
            continue

def _carve_mp4_mov(mm: mmap.mmap, report: List, found: set, out: str):
    """
    Carves MP4 and MOV by walking the Atom/Box structure.
    Both formats use ISO Base Media File Format (ISOBMFF).
    Start with 'ftyp'. Read size, jump to next atom. Repeat until EOF.
    """
    # Common signature is 'ftyp' at offset 4. 
    # The first 4 bytes are size (Big Endian).
    
    # We scan for 'ftyp' to find the start
    for match in re.finditer(b'ftyp', mm):
        pos = match.start() - 4 # Jump back to size
        if pos < 0 or pos in found: continue
        
        # Verify it looks like a size (first 4 bytes)
        try:
            # Walk the atoms
            current_pos = pos
            valid_chain = True
            
            while current_pos < len(mm):
                if current_pos + 8 > len(mm): 
                    valid_chain = False
                    break
                
                # Read Atom Size (Big Endian) and Type
                atom_size = struct.unpack('>I', mm[current_pos:current_pos+4])[0]
                atom_type = mm[current_pos+4:current_pos+8]
                
                # Validate common atom types to ensure we haven't drifted into noise
                # ftyp, moov, mdat, free, wide, skip, pnot, udta, uuid
                valid_atoms = [b'ftyp', b'moov', b'mdat', b'free', b'wide', b'skip', b'pnot', b'udta', b'uuid', b'meta']
                if atom_type not in valid_atoms and not atom_type.islower():
                    # Stop if we hit something weird. 
                    # If we processed at least one valid 'mdat' or 'moov', we consider it a file.
                    break
                
                if atom_size == 1:
                    # 64-bit size (Extended size is next 8 bytes)
                    if current_pos + 16 > len(mm): break
                    atom_size = struct.unpack('>Q', mm[current_pos+8:current_pos+16])[0]
                elif atom_size == 0:
                    # Atom extends to end of file (rare in fragments, common in streams)
                    atom_size = len(mm) - current_pos
                
                current_pos += atom_size
            
            # If we walked successfully, 'current_pos' is the end of the file.
            total_size = current_pos - pos
            if total_size > 1024: # Minimum valid size
                data = mm[pos : current_pos]
                
                # Distinguish MP4 vs MOV based on 'ftyp' major brand
                subtype = "mp4"
                brand = mm[pos+8:pos+12]
                if brand in [b'qt  ', b'moov']: subtype = "mov"
                
                _save_and_report(out, subtype, pos, data, report, found)

        except Exception:
            continue

def _carve_mpg(mm: mmap.mmap, report: List, found: set, out: str):
    """
    MPEG-1/2 Program Stream (PS).
    Header: Pack Header start code '00 00 01 BA'.
    Footer: Program End Code '00 00 01 B9'.
    """
    start_code = b'\x00\x00\x01\xba'
    end_code = b'\x00\x00\x01\xb9'
    
    for match in re.finditer(re.escape(start_code), mm):
        pos = match.start()
        if pos in found: continue
        
        # Search for the end code
        end_pos_match = mm.find(end_code, pos)
        
        if end_pos_match != -1:
            end_pos = end_pos_match + 4
            data = mm[pos : end_pos]
            _save_and_report(out, "mpg", pos, data, report, found)

def _carve_flv(mm: mmap.mmap, report: List, found: set, out: str):
    """
    FLV (Flash Video).
    Header: 'FLV' (3 bytes) + Version (1 byte).
    Structure: Header (9 bytes) + PreviousTagSize0 (4 bytes) + FLV Tags...
    Detection: We scan for FLV header, then walk tags to find end.
    """
    header_sig = b'FLV\x01'
    
    for match in re.finditer(re.escape(header_sig), mm):
        pos = match.start()
        if pos in found: continue
        
        try:
            # Parse header
            if pos + 9 > len(mm): continue
            data_offset = struct.unpack('>I', mm[pos+5:pos+9])[0]
            
            # Start walking tags at data_offset
            curr = pos + data_offset + 4 # Skip PreviousTagSize0
            
            while curr < len(mm):
                if curr + 11 > len(mm): break
                
                # Tag Header: Type(1) + DataSize(3) + Timestamp(4) + StreamID(3)
                # DataSize is 3 bytes (Big Endian)
                tag_size_bytes = b'\x00' + mm[curr+1:curr+4]
                data_size = struct.unpack('>I', tag_size_bytes)[0]
                
                # Total Tag Size = 11 (Header) + DataSize + 4 (PreviousTagSize)
                total_tag_len = 11 + data_size + 4
                
                curr += total_tag_len
                
                # Basic validation: Check if next 4 bytes match the tag size we just read
                # (PreviousTagSize field of the *next* tag should equal this tag's size)
                if curr + 4 <= len(mm):
                   prev_size = struct.unpack('>I', mm[curr-4:curr])[0]
                   # Note: The logic for PrevTagSize is strict. 
                   # It equals the size of the *data* + 11.
                   if prev_size != (11 + data_size):
                       # Chain broken, file likely ended previous loop
                       curr -= total_tag_len # Revert last step
                       break
            
            total_len = curr - pos
            if total_len > 100:
                data = mm[pos : pos+total_len]
                _save_and_report(out, "flv", pos, data, report, found)

        except Exception:
            continue

# --- Helper to Save and Update 'Found' Set ---
def _save_and_report(out, ext, pos, data, report, found):
    filepath = _save_file(out, f"{ext}_{pos}", ext, data)
    if filepath:
        report.append({
            "filename": os.path.basename(filepath),
            "type": f"{ext.upper()} Video",
            "size_bytes": len(data),
            "details": f"Found at offset {pos}"
        })
        # Mark bytes as found to avoid overlap (L0/L1 assumption)
        # For huge files, we can just mark the start/end or use a range object, 
        # but for simple sets:
        for i in range(pos, pos + len(data), 1024): # Optimization: Sparse marking
            found.add(i)
        found.add(pos) # Ensure start is marked

def carve(input_file_path: str, output_dir_path: str) -> List[Dict]:
    """
    Main entry point for Video Carving.
    """
    report, found = [], set()
    
    try:
        with open(input_file_path, 'rb') as f:
            # Use mmap for efficiency
            with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
                
                # 1. Carve Container Formats (AVI, WMV)
                _carve_avi(mm, report, found, output_dir_path)
                _carve_wmv(mm, report, found, output_dir_path)
                
                # 2. Carve Atom-Based Formats (MP4, MOV)
                _carve_mp4_mov(mm, report, found, output_dir_path)
                
                # 3. Carve Stream Formats (MPG, FLV)
                _carve_mpg(mm, report, found, output_dir_path)
                _carve_flv(mm, report, found, output_dir_path)

    except Exception as e:
        return [{"error": f"Video carver failed: {str(e)}"}]
    
    return report