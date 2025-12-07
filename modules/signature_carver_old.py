from typing import List, Dict
import os

# --- Import Standard Carvers (L0/L1) ---
from modules.carvers.archive_carver import carve as carve_archives
# FIXED: graphic_carver.py has carve_by_signature function
from modules.carvers.graphic_carver import carve_by_signature as carve_graphics
from modules.carvers.audio_carver import carve as carve_audio
from modules.carvers.document_carver import carve as carve_documents
from modules.carvers.video_carver import carve as carve_video

# --- Import Advanced Carvers (L2-L5) ---
# 1. Advanced Documents
from modules.carvers.AdvancedDoc_carver import carve_advanced as carve_documents_deep
# 2. Advanced Multimedia/Audio
from modules.carvers.AdvancedAudio_carver import carve_advanced as carve_multimedia_deep
# 3. Advanced Archives
from modules.carvers.AdvancedArchive_carver import carve_advanced as carve_archives_deep
# 4. Advanced Graphics
from modules.carvers.AdvancedGraphic_carver import carve_advanced as carve_graphics_deep
# 5. Advanced Video (New Integration)
from modules.carvers.AdvancedVideo_carver import carve_advanced as carve_video_deep

# --- Register Carvers ---
SPECIALIST_CARVERS = {
    # Standard Carvers (Fast, L0/L1)
    'archive': carve_archives,
    'graphic': carve_graphics,
    'audio': carve_audio,
    'documents': carve_documents,
    'video': carve_video,

    # Advanced Carvers (Deep Scan, L2-L5)
    'documents_advanced': carve_documents_deep,
    'multimedia_advanced': carve_multimedia_deep,
    'archive_advanced': carve_archives_deep,
    'graphic_advanced': carve_graphics_deep,
    'video_advanced': carve_video_deep
}

def carve_by_signature(input_path: str, output_path: str, file_type_filter: str = None) -> List[Dict]:
    """
    The main entry point for the carving process.
    Allows selecting a specific specialist or running all standard carvers.
    """
    master_report = []
    
    if file_type_filter:
        file_type_filter = file_type_filter.lower()

    print(f"--- Starting Unified Carving Process (Filter: {file_type_filter or 'All Standard'}) ---")

    # 1. Specific Specialist Requested
    #    (e.g., filter='video_advanced' will run ONLY the deep video carver)
    if file_type_filter and file_type_filter in SPECIALIST_CARVERS:
        specialist_carver = SPECIALIST_CARVERS[file_type_filter]
        specialist_name = file_type_filter
        print(f"-> Running specialist: {specialist_name}...")
        
        try:
            report_from_specialist = specialist_carver(input_path, output_path)
            master_report.extend(report_from_specialist)
        except Exception as e:
            master_report.append({"error": f"The {specialist_name} carver failed: {e}"})

    # 2. Run All Carvers (Default Behavior)
    else:
        if file_type_filter:
            print(f"Warning: Filter '{file_type_filter}' not recognized. Running all standard carvers.")

        for name, carver_func in SPECIALIST_CARVERS.items():
            # Skip the 'advanced' carvers in default 'Run All' mode to save time.
            # They must be called explicitly via filter='video_advanced', etc.
            if name.endswith('_advanced'):
                continue

            print(f"-> Running specialist: {name}...")
            try:
                report_from_specialist = carver_func(input_path, output_path)
                master_report.extend(report_from_specialist)
            except Exception as e:
                master_report.append({"error": f"The {name} carver failed: {e}"})

    print(f"--- Unified Carving Complete. Found {len(master_report)} total items. ---")
    return master_report