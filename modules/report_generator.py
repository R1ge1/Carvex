import json
import csv
from datetime import datetime
import os


def generate_report(info_lines, output_path, formats=('txt', 'json', 'csv'), metadata=None):
    """
    Generates reports in multiple formats based on the data from the carvers.
    """
    # Prevent errors by handling cases where no files were found.
    if not info_lines:
        print("Warning: No information provided for report generation.")
        return []
    
    # Establishes a base name for report files and generates a timestamp.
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
            # --- Text Report Generation ---
            if fmt == 'txt':
                output_file = f"{base_path}.txt"
                with open(output_file, 'w', encoding='utf-8') as f:
                    f.write(f"{'='*50}\n")
                    f.write(f"FILE CARVING REPORT\n".center(50))
                    f.write(f"{'='*50}\n\n")
                    f.write(f"Generated On: {default_metadata['timestamp']}\n")
                    f.write(f"Total Items Found: {default_metadata['items_found']}\n")
                    f.write("-" * 50 + "\n\n")
                    
                    for item in info_lines:
                        if isinstance(item, dict):
                            fname = item.get('filename', 'N/A')
                            ftype = item.get('type', 'N/A')
                            fsize = item.get('size_bytes', 0)
                            details = item.get('details', '')
                            f.write(f"• Found: {fname:<30} | Type: {ftype:<20} | Size: {fsize} bytes | {details}\n")
                        else:
                            # Fallback for simple string-based report lines.
                            f.write(f"• {item}\n")
                            
                generated_files.append(output_file)
            
            # --- JSON Report Generation ---
            elif fmt == 'json':
                output_file = f"{base_path}.json"
                report = {
                    "metadata": default_metadata,
                    "results": info_lines
                }
                with open(output_file, 'w', encoding='utf-8') as f:
                    json.dump(report, f, indent=2, ensure_ascii=False)
                generated_files.append(output_file)
            
            
        except Exception as e:
            print(f"Error: Failed to generate {fmt} report: {e}")
    
    return generated_files
