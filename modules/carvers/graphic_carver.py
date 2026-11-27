import mmap
import os
import re
import struct
from tqdm import tqdm
from typing import List, Dict

BLOCK_SIZE = 512

class JPEGCarver:
    """Specialized class for JPG carving with better validation"""
    
    @staticmethod
    def is_valid_jpeg_header(data, pos):
        """Check if this is a valid JPEG header starting at position pos"""
        if pos + 4 >= len(data):
            return False
        
        # Must start with FF D8 FF
        if data[pos:pos+3] != b'\xff\xd8\xff':
            return False
        
        # The fourth byte should be a valid JPEG marker
        marker = data[pos+3]
        valid_markers = [
            0xE0, 0xE1, 0xE2,  # APPn markers (JFIF, Exif, etc.)
            0xE3, 0xE4, 0xE5, 0xE6, 0xE7, 0xE8, 0xE9, 0xEA, 0xEB, 0xEC, 0xED, 0xEE, 0xEF,
            0xDB,  # DQT
            0xC0, 0xC2,  # SOF0, SOF2
            0xC4,  # DHT
            0xDA,  # SOS
            0xFE,  # COM
            0xDD,  # DRI
        ]
        
        # For now, accept any marker starting with 0xFF
        return True
    
    @staticmethod
    def find_jpeg_end(data, start_pos, max_size=50*1024*1024):
        """Find the end of a JPEG file by parsing its structure"""
        if start_pos + 4 >= len(data):
            return start_pos
        
        pos = start_pos
        max_pos = min(start_pos + max_size, len(data))
        
        # Skip the header (FF D8 FF)
        pos += 2
        
        while pos < max_pos - 1:
            # Look for markers (always start with 0xFF)
            if data[pos] != 0xFF:
                pos += 1
                continue
            
            marker = data[pos+1] if pos+1 < max_pos else 0
            
            # End of Image marker
            if marker == 0xD9:  # FF D9
                return pos + 2
            
            # Restart markers (RSTn) - no length field
            if 0xD0 <= marker <= 0xD7:
                pos += 2
                continue
            
            # Markers with length field
            if pos + 3 >= max_pos:
                break
            
            # Get segment length (big-endian)
            try:
                length = struct.unpack('>H', data[pos+2:pos+4])[0]
                if length < 2:
                    break
                
                # Move to next segment
                pos += length
            except:
                break
        
        # If we didn't find EOI, look for next header
        for search_pos in range(start_pos + 100, max_pos, 100):
            if search_pos + 10 < max_pos:
                # Check for next JPEG header
                if data[search_pos] == 0xFF and data[search_pos+1] == 0xD8:
                    return search_pos
        
        return max_pos
    
    @staticmethod
    def validate_jpeg_structure(data):
        """Validate the JPEG structure"""
        if len(data) < 100:
            return False
        
        # Must start with FF D8
        if data[0:2] != b'\xff\xd8':
            return False
        
        # Must end with FF D9
        if data[-2:] != b'\xff\xd9':
            return False
        
        # Check for common markers in reasonable positions
        has_app0 = b'JFIF' in data[:100] or b'Exif' in data[:100]
        has_dqt = b'\xff\xdb' in data[:500]
        has_sof = any(marker in data[:500] for marker in [b'\xff\xc0', b'\xff\xc2'])
        has_sos = b'\xff\xda' in data
        
        # A valid JPEG should have at least some of these
        return has_sos and (has_dqt or has_sof or has_app0)

def is_valid_pcx_strict(data):
    """STRICT PCX validator with comprehensive checks"""
    if len(data) < 128:
        return False
    
    try:
        # 1. Manufacturer byte (must be 0x0A)
        if data[0] != 0x0A:
            return False
        
        # 2. Version (0=2.5, 2=2.8 with palette, 3=2.8 w/o palette, 5=3.0)
        version = data[1]
        if version not in [0, 2, 3, 5]:
            return False
        
        # 3. Encoding (must be 0 or 1, where 1=RLE is most common)
        encoding = data[2]
        if encoding not in [0, 1]:
            return False
        
        # 4. Bits per pixel per plane
        bpp = data[3]
        if bpp not in [1, 2, 4, 8, 24]:
            return False
        
        # 5. Window coordinates (Xmin, Ymin, Xmax, Ymax)
        xmin = struct.unpack('<H', data[4:6])[0]
        ymin = struct.unpack('<H', data[6:8])[0]
        xmax = struct.unpack('<H', data[8:10])[0]
        ymax = struct.unpack('<H', data[10:12])[0]
        
        # Check for reasonable dimensions
        if xmin >= xmax or ymin >= ymax:
            return False
        if (xmax - xmin) > 10000 or (ymax - ymin) > 10000:
            return False
        
        # 6. HDpi and VDpi (should be reasonable values, often 72, 96, 300)
        hdpi = struct.unpack('<H', data[12:14])[0]
        vdpi = struct.unpack('<H', data[14:16])[0]
        if hdpi > 1200 or vdpi > 1200:
            return False
        
        # 7. Color planes
        color_planes = data[65]
        if color_planes not in [1, 3, 4]:
            return False
        
        # 8. Bytes per line per plane
        bytes_per_line = struct.unpack('<H', data[66:68])[0]
        if bytes_per_line == 0 or bytes_per_line > 10000:
            return False
        
        # 9. Palette info (for 8-bit or less images)
        if bpp <= 8:
            # Check palette type (1=color/bw, 2=grayscale)
            palette_type = struct.unpack('<H', data[68:70])[0]
            if palette_type not in [1, 2]:
                return False
        
        # 10. Check for palette at the end (for 8-bit or less)
        if bpp == 8 and version in [0, 2, 3, 5]:
            # For 8-bit images, there should be a 768-byte palette at the end
            if len(data) >= 768:
                palette_start = len(data) - 768
                # First palette entry should be 0x00 (black)
                if palette_start >= 0 and data[palette_start] != 0:
                    return False
        
        return True
    except (struct.error, IndexError, ValueError):
        return False

def is_valid_pcx_fast(data):
    """Fast PCX validator - less strict but fewer false positives"""
    if len(data) < 128:
        return False
    
    try:
        # Basic checks only
        if data[0] != 0x0A:
            return False
        
        # Version check
        version = data[1]
        if version > 5:  # Valid versions: 0, 2, 3, 5
            return False
        
        # Encoding check
        encoding = data[2]
        if encoding > 1:  # 0=no compression, 1=RLE
            return False
        
        # Bits per pixel check
        bpp = data[3]
        if bpp not in [1, 2, 4, 8, 24]:
            return False
        
        # Check window coordinates for non-zero dimensions
        xmin = struct.unpack('<H', data[4:6])[0]
        ymin = struct.unpack('<H', data[6:8])[0]
        xmax = struct.unpack('<H', data[8:10])[0]
        ymax = struct.unpack('<H', data[10:12])[0]
        
        if xmax <= xmin or ymax <= ymin:
            return False
        
        # Check for absurdly large dimensions
        if (xmax - xmin) > 16000 or (ymax - ymin) > 16000:
            return False
        
        return True
    except:
        return False

def is_valid_bmp(data):
    """Enhanced BMP validator"""
    if len(data) < 54:
        return False
    try:
        if data[0:2] != b'BM':
            return False
        
        file_size = struct.unpack('<I', data[2:6])[0]
        if not (54 < file_size <= 100 * 1024 * 1024):
            return False
        
        reserved = struct.unpack('<I', data[6:10])[0]
        if reserved != 0:
            return False
        
        return True
    except:
        return False

def find_bmp_footer(data, start_pos):
    """Find BMP end using header size"""
    if len(data) < start_pos + 54:
        return start_pos + 54
    
    try:
        file_size = struct.unpack('<I', data[start_pos+2:start_pos+6])[0]
        end_pos = start_pos + file_size
        
        if end_pos <= len(data):
            return end_pos
    except:
        pass
    
    return min(start_pos + 100 * 1024 * 1024, len(data))

def carve_by_signature(input_file, output_dir):
    if not os.path.isfile(input_file):
        raise FileNotFoundError(f"Missing input file: {input_file}")
    
    os.makedirs(output_dir, exist_ok=True)
    
    # Create subdirectories for each file type
    jpg_dir = os.path.join(output_dir, "jpg_files")
    png_dir = os.path.join(output_dir, "png_files")
    bmp_dir = os.path.join(output_dir, "bmp_files")
    gif_dir = os.path.join(output_dir, "gif_files")
    tiff_dir = os.path.join(output_dir, "tiff_files")
    pcx_dir = os.path.join(output_dir, "pcx_files")
    
    for d in [jpg_dir, png_dir, bmp_dir, gif_dir, tiff_dir, pcx_dir]:
        os.makedirs(d, exist_ok=True)
    
    report = []
    
    with open(input_file, 'rb') as f:
        data = f.read()
    
    total_size = len(data)
    
    print(f"[*] Scanning {total_size} bytes...\n")
    
    # --- JPG CARVING ---
    print("[*] Carving JPG files...")
    jpg_count = 0
    
    pos = 0
    while pos < total_size - 10:
        # Find potential JPG start
        pos = data.find(b'\xff\xd8\xff', pos)
        if pos == -1:
            break
        
        # Validate header
        if not JPEGCarver.is_valid_jpeg_header(data, pos):
            pos += 1
            continue
        
        # Find the end
        end_pos = JPEGCarver.find_jpeg_end(data, pos)
        
        # Extract the data
        jpg_data = data[pos:end_pos]
        
        # Validate structure
        if len(jpg_data) >= 512 and JPEGCarver.validate_jpeg_structure(jpg_data):
            filename = f"jpg_{jpg_count}.jpg"
            output_path = os.path.join(jpg_dir, filename)
            
            try:
                with open(output_path, 'wb') as out:
                    out.write(jpg_data)
                
                report.append(f"JPG @ {pos}-{end_pos} -> {filename} ({len(jpg_data)} bytes)")
                jpg_count += 1
                print(f"  [+] Found JPG at offset {pos}")
            except Exception as e:
                report.append(f"[!] Failed to write JPG at {pos}: {str(e)}")
        
        pos = end_pos
    
    # --- PNG CARVING ---
    print("[*] Carving PNG files...")
    png_count = 0
    pos = 0
    
    while pos < total_size:
        pos = data.find(b'\x89PNG\r\n\x1a\n', pos)
        if pos == -1:
            break
        
        # Find IEND footer
        end_pos = data.find(b'IEND\xaeB`\x82', pos)
        if end_pos == -1:
            # No footer found, try next header or max size
            next_header = data.find(b'\x89PNG\r\n\x1a\n', pos + 8)
            if next_header != -1:
                end_pos = next_header
            else:
                end_pos = min(pos + 50*1024*1024, total_size)
        else:
            end_pos += 8  # Include the IEND chunk
        
        png_data = data[pos:end_pos]
        if 64 <= len(png_data) <= 50*1024*1024:
            filename = f"png_{png_count}.png"
            output_path = os.path.join(png_dir, filename)
            
            try:
                with open(output_path, 'wb') as out:
                    out.write(png_data)
                report.append(f"PNG @ {pos}-{end_pos} -> {filename} ({len(png_data)} bytes)")
                png_count += 1
                print(f"  [+] Found PNG at offset {pos}")
            except Exception as e:
                report.append(f"[!] Failed to write PNG at {pos}: {str(e)}")
        
        pos = end_pos
    
    # --- BMP CARVING ---
    print("[*] Carving BMP files...")
    bmp_count = 0
    pos = 0
    
    while pos < total_size:
        pos = data.find(b'BM', pos)
        if pos == -1:
            break
        
        # Find end using header size
        if pos + 54 <= total_size:
            try:
                file_size = struct.unpack('<I', data[pos+2:pos+6])[0]
                if 54 < file_size <= 100*1024*1024:
                    end_pos = min(pos + file_size, total_size)
                    bmp_data = data[pos:end_pos]
                    
                    if is_valid_bmp(bmp_data):
                        filename = f"bmp_{bmp_count}.bmp"
                        output_path = os.path.join(bmp_dir, filename)
                        
                        try:
                            with open(output_path, 'wb') as out:
                                out.write(bmp_data)
                            report.append(f"BMP @ {pos}-{end_pos} -> {filename} ({len(bmp_data)} bytes)")
                            bmp_count += 1
                            print(f"  [+] Found BMP at offset {pos}")
                        except Exception as e:
                            report.append(f"[!] Failed to write BMP at {pos}: {str(e)}")
            except:
                pass
        
        pos += 2
    
    # --- GIF CARVING ---
    print("[*] Carving GIF files...")
    gif_count = 0
    pos = 0
    
    while pos < total_size:
        pos = data.find(b'GIF8', pos)
        if pos == -1:
            break
        
        # Check for GIF87a or GIF89a
        if pos + 6 <= total_size and data[pos+3:pos+6] in [b'7a\x00', b'9a\x00']:
            # Find end marker (0x3B)
            end_pos = data.find(b'\x00\x3b', pos)
            if end_pos == -1:
                # Look for next header or use max size
                next_header = data.find(b'GIF8', pos + 6)
                if next_header != -1:
                    end_pos = next_header
                else:
                    end_pos = min(pos + 10*1024*1024, total_size)
            else:
                end_pos += 2
            
            gif_data = data[pos:end_pos]
            if 35 <= len(gif_data) <= 10*1024*1024:
                filename = f"gif_{gif_count}.gif"
                output_path = os.path.join(gif_dir, filename)
                
                try:
                    with open(output_path, 'wb') as out:
                        out.write(gif_data)
                    report.append(f"GIF @ {pos}-{end_pos} -> {filename} ({len(gif_data)} bytes)")
                    gif_count += 1
                    print(f"  [+] Found GIF at offset {pos}")
                except Exception as e:
                    report.append(f"[!] Failed to write GIF at {pos}: {str(e)}")
        
        pos += 1
    
    # --- TIFF CARVING ---
    print("[*] Carving TIFF files...")
    tiff_count = 0
    
    for header in [b'\x49\x49\x2a\x00', b'\x4d\x4d\x00\x2a']:
        pos = 0
        while pos < total_size:
            pos = data.find(header, pos)
            if pos == -1:
                break
            
            # Try to find a reasonable end point
            end_pos = min(pos + 100*1024*1024, total_size)
            tiff_data = data[pos:end_pos]
            
            # Additional TIFF validation
            if len(tiff_data) >= 100:
                # Check for IFD structure
                try:
                    if header == b'\x49\x49\x2a\x00':  # Little endian
                        ifd_offset = struct.unpack('<I', tiff_data[4:8])[0]
                    else:  # Big endian
                        ifd_offset = struct.unpack('>I', tiff_data[4:8])[0]
                    
                    if ifd_offset < 8 or ifd_offset >= len(tiff_data):
                        pos += 4
                        continue
                except:
                    pos += 4
                    continue
            
            if 100 <= len(tiff_data) <= 100*1024*1024:
                filename = f"tiff_{tiff_count}.tif"
                output_path = os.path.join(tiff_dir, filename)
                
                try:
                    with open(output_path, 'wb') as out:
                        out.write(tiff_data)
                    report.append(f"TIFF @ {pos}-{end_pos} -> {filename} ({len(tiff_data)} bytes)")
                    tiff_count += 1
                    print(f"  [+] Found TIFF at offset {pos}")
                except Exception as e:
                    report.append(f"[!] Failed to write TIFF at {pos}: {str(e)}")
            
            pos += 4
    
    # --- PCX CARVING (IMPROVED) ---
    print("[*] Carving PCX files...")
    pcx_count = 0
    
    # Instead of looking for 0x0A alone, look for more complete PCX header patterns
    pcx_patterns = [
        b'\x0a\x00',  # Version 0 (PC Paintbrush 2.5)
        b'\x0a\x02',  # Version 2 (PC Paintbrush 2.8 with palette)
        b'\x0a\x03',  # Version 3 (PC Paintbrush 2.8 w/o palette)
        b'\x0a\x05',  # Version 5 (PC Paintbrush 3.0+)
    ]
    
    for pattern in pcx_patterns:
        pos = 0
        while pos < total_size - 128:
            pos = data.find(pattern, pos)
            if pos == -1:
                break
            
            # We found a potential PCX header starting at pos
            if pos + 128 <= total_size:
                # Extract 128 bytes for header validation
                header_data = data[pos:pos+128]
                
                # Use fast validator first
                if is_valid_pcx_fast(header_data):
                    # Estimate file size based on header info
                    try:
                        xmin = struct.unpack('<H', header_data[4:6])[0]
                        ymin = struct.unpack('<H', header_data[6:8])[0]
                        xmax = struct.unpack('<H', header_data[8:10])[0]
                        ymax = struct.unpack('<H', header_data[10:12])[0]
                        bpp = header_data[3]
                        encoding = header_data[2]
                        bytes_per_line = struct.unpack('<H', header_data[66:68])[0]
                        color_planes = header_data[65]
                        
                        # Calculate approximate size
                        width = xmax - xmin + 1
                        height = ymax - ymin + 1
                        
                        if encoding == 1:  # RLE compression
                            # For RLE, use conservative estimate
                            estimated_size = 128 + (width * height * bpp * color_planes) // 8
                        else:  # No compression
                            estimated_size = 128 + (bytes_per_line * color_planes * height)
                        
                        # Add palette size for 8-bit images
                        if bpp == 8:
                            estimated_size += 768
                        
                        # Cap at reasonable maximum
                        estimated_size = min(estimated_size, 10*1024*1024)
                        end_pos = min(pos + estimated_size, total_size)
                        
                        pcx_data = data[pos:end_pos]
                        
                        # Use strict validator on the full data
                        if is_valid_pcx_strict(pcx_data):
                            filename = f"pcx_{pcx_count}.pcx"
                            output_path = os.path.join(pcx_dir, filename)
                            
                            try:
                                with open(output_path, 'wb') as out:
                                    out.write(pcx_data)
                                report.append(f"PCX @ {pos}-{end_pos} -> {filename} ({len(pcx_data)} bytes)")
                                pcx_count += 1
                                print(f"  [+] Found PCX at offset {pos}")
                            except Exception as e:
                                report.append(f"[!] Failed to write PCX at {pos}: {str(e)}")
                    except:
                        pass
            
            pos += 2
    
    print(f"\n[*] Carving complete!")
    print(f"[+] JPG files found: {jpg_count}")
    print(f"[+] PNG files found: {png_count}")
    print(f"[+] BMP files found: {bmp_count}")
    print(f"[+] GIF files found: {gif_count}")
    print(f"[+] TIFF files found: {tiff_count}")
    print(f"[+] PCX files found: {pcx_count}")
    
    # Save report to file
    report_file = os.path.join(output_dir, "carving_report.txt")
    with open(report_file, 'w') as f:
        f.write("Data Carving Report\n")
        f.write("=" * 50 + "\n")
        f.write(f"Input file: {input_file}\n")
        f.write(f"Output directory: {output_dir}\n")
        f.write(f"Total bytes scanned: {total_size}\n")
        f.write("\n")
        f.write("Files found:\n")
        f.write("-" * 50 + "\n")
        f.write(f"JPG: {jpg_count} files\n")
        f.write(f"PNG: {png_count} files\n")
        f.write(f"BMP: {bmp_count} files\n")
        f.write(f"GIF: {gif_count} files\n")
        f.write(f"TIFF: {tiff_count} files\n")
        f.write(f"PCX: {pcx_count} files\n")
        f.write("\n")
        f.write("Detailed recovery log:\n")
        f.write("-" * 50 + "\n")
        for entry in report:
            f.write(entry + "\n")
    
    print(f"[+] Report saved to: {report_file}")
    
    return report