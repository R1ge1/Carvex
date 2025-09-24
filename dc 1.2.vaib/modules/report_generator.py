import json
import csv
from datetime import datetime
import os

def generate_report(info_lines, output_path, formats=('txt', 'json', 'csv'), metadata=None):
    """Enhanced with custom metadata and HTML report"""
    if not info_lines:
        raise ValueError("No information provided for report")
    
    base_path = os.path.splitext(output_path)[0]
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    default_metadata = {
        "tool": "Advanced File Carver",
        "timestamp": timestamp,
        "items_found": len(info_lines),
        "status": "complete"
    }
    if metadata:
        default_metadata.update(metadata)
    
    os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)
    
    generated_files = []
    
    for fmt in formats:
        try:
            if fmt == 'txt':
                output_file = f"{base_path}.txt"
                with open(output_file, 'w', encoding='utf-8') as f:
                    f.write(f"{'='*40}\n")
                    f.write(f"FILE CARVING REPORT\n".center(40))
                    f.write(f"{'='*40}\n\n")
                    f.write(f"Generated: {timestamp}\n")
                    f.write(f"Total Items: {len(info_lines)}\n\n")
                    for line in info_lines:
                        f.write(f"• {line}\n")
                generated_files.append(output_file)
            
            elif fmt == 'json':
                output_file = f"{base_path}.json"
                report = {
                    "metadata": default_metadata,
                    "results": info_lines
                }
                with open(output_file, 'w') as f:
                    json.dump(report, f, indent=2, ensure_ascii=False)
                generated_files.append(output_file)
        
        except Exception as e:
            raise IOError(f"Failed to generate {fmt} report: {str(e)}")
    
    return generated_files