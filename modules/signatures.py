# signatures.py

#VALIDATOR FUNCTIONS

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
       
        valid = (
            data[0] == 0x0A and  
            data[1] in {0,1,2,3,4,5} and 
            data[2] in {0,1} and  
            data[3] in {1,2,4,8,24} and  
            int.from_bytes(data[8:10], 'little') > 0 and  
            int.from_bytes(data[10:12], 'little') > 0  
        )
        
        # Calculate expected file size
        if valid:
            return len(data) >= 128
        return False
    except:
        return False

def is_valid_bmp(data):
    """Basic validation for BMP/DIB format"""
    if not data.startswith(b'BM'):
        return False
    if len(data) < 54:
        return False
    return True
def is_valid_tif(data):
    """Basic validation for TIF format"""
    if len(data) < 100:
        return False
    return True

def is_valid_pdf(data):
    """Basic validation for PDF format"""
    # Header is %PDF
    if not data.startswith(b'%PDF'):
        return False
    # Check minimum size
    if len(data) < 100:
        return False
    return True

#  VALIDATOR FUNCTION FOR OOXML
def is_valid_ooxml(data, file_type):
    """
    Validates OOXML files (DOCX, XLSX, PPTX) using two checks:
    1. The mandatory ZIP header (PK\x03\x04).
    2. The universal OOXML marker ([Content_Types].xml).
    3. The file-specific content path (document.xml, etc.).
    """
    # 1. Check for ZIP header (PK\x03\x04)
    if not data.startswith(b'PK\x03\x04'):
        return False
    
    # 2. Check for minimum size
    if len(data) < 5 * 1024:
        return False
    
    if b'[Content_Types].xml' not in data[:8192]: 
        return False

    # 3. Check for the essential internal files (file-specific)
    if b'word/document.xml' in data and file_type == 'docx':
        return True
    if b'xl/workbook.xml' in data and file_type == 'xlsx':
        return True
    if b'ppt/presentation.xml' in data and file_type == 'pptx':
        return True

    return False

# SIGNATURE DATABASE 

FILE_SIGNATURES = {
    'jpg': {
        'header': (b'\xff\xd8\xff\xe0', b'\xff\xd8\xff\xe1'),
        'footer': b'\xff\xd9',
        'validator': is_valid_jpeg,
        'min_size': 1024,
        'max_size': 50*1024*1024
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
        'validator': is_valid_bmp,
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
        'validator': is_valid_tif,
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
    },
    'pdf': {
        'header': b'%PDF', 
        'footer': None, 
        'validator': is_valid_pdf,
        'min_size': 100,
        'max_size': 100*1024*1024, 
    },
    
    #  OOXML FILES 
    'docx': {
        'header': b'PK\x03\x04', 
        'footer': b'\x50\x4b\x05\x06', # ZIP EOCD Footer
        'validator': lambda d, f='docx': is_valid_ooxml(d, f),
        'min_size': 5*1024,
        'max_size': 100*1024*1024, 
    },
    'xlsx': {
        'header': b'PK\x03\x04', 
        'footer': b'\x50\x4b\x05\x06', # ZIP EOCD Footer
        'validator': lambda d, f='xlsx': is_valid_ooxml(d, f),
        'min_size': 5*1024,
        'max_size': 100*1024*1024, 
    },
    'pptx': {
        'header': b'PK\x03\x04', 
        'footer': b'\x50\x4b\x05\x06', # ZIP EOCD Footer
        'validator': lambda d, f='pptx': is_valid_ooxml(d, f),
        'min_size': 5*1024,
        'max_size': 100*1024*1024, 
    }
}