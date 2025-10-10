# modules/signature_carver.py (Upgraded with Filter Logic)

from typing import List, Dict

# Import the 'carve' function from every specialist module
from modules.carvers.archive_carver import carve as carve_archives
from modules.carvers.graphic_carver import carve as carve_graphics
from modules.carvers.audio_carver import carve as carve_audio
from modules.carvers.document_carver import carve as carve_documents
# Add new imports here as your team creates more carvers...

# NEW: A dictionary to map file types to their carver functions
# The keys (e.g., 'graphic') are the filter strings.
SPECIALIST_CARVERS = {
    'archive': carve_archives,
    'graphic': carve_graphics,
    'audio': carve_audio,
    'documents': carve_documents,
}

def carve_by_signature(input_path: str, output_path: str, file_type_filter: str = None) -> List[Dict]:
    """
    This is the main hub function. It can now selectively run carvers based on a filter.
    If no filter is provided, it runs all of them.
    """
    master_report = []
    
    # Make the filter case-insensitive
    if file_type_filter:
        file_type_filter = file_type_filter.lower()

    print(f"--- Starting Unified Carving Process (Filter: {file_type_filter or 'None'}) ---")

    # If a specific file type is requested, run only that carver
    if file_type_filter and file_type_filter in SPECIALIST_CARVERS:
        
        specialist_carver = SPECIALIST_CARVERS[file_type_filter]
        specialist_name = specialist_carver.__name__
        print(f"-> Running specialist: {specialist_name}...")
        
        try:
            report_from_specialist = specialist_carver(input_path, output_path)
            master_report.extend(report_from_specialist)
        except Exception as e:
            master_report.append({"error": f"The {specialist_name} carver failed: {e}"})

    # If no filter is provided, run all carvers
    else:
        if file_type_filter:
            print(f"Warning: Filter '{file_type_filter}' not recognized. Running all carvers.")

        for specialist_name, specialist_carver in SPECIALIST_CARVERS.items():
            print(f"-> Running specialist: {specialist_name}...")
            try:
                report_from_specialist = specialist_carver(input_path, output_path)
                master_report.extend(report_from_specialist)
            except Exception as e:
                master_report.append({"error": f"The {specialist_name} carver failed: {e}"})

    print(f"--- Unified Carving Complete. Found {len(master_report)} total items. ---")
    return master_report