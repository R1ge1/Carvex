https://img.shields.io/badge/Python-3.8%252B-blue
https://img.shields.io/badge/GUI-CustomTkinter-green
https://img.shields.io/badge/License-MIT-yellow
https://img.shields.io/badge/Platform-Windows%2520%257C%2520Linux%2520%257C%2520macOS-lightgrey

A powerful forensic data recovery application with a modern GUI that specializes in signature-based file carving and fragmentation analysis for digital forensics investigations. Based on the Cfreds NIST forensic recovery levels.

✨ Features
1. Signature Carving
Graphic Files: JPG, PNG, BMP, GIF, TIFF, PCX

Document Files: PDF, DOC, DOCX, XLS, XLSX, PPT, PPTX

Archive Files: ZIP, RAR, 7Z

Audio/Video Files: MP3, MP4, AVI, WAV

Advanced Validation: Strict header/footer validation with structural verification

2. Fragmentation Analysis
Sequential fragmentation recovery

Structural and pointer correction logic

Deep scanning capabilities

Comprehensive fragmentation reports

3.  Modern GUI Interface
Multi-page navigation (Home → Selection → Process)

Dark theme with professional color palette

Real-time progress tracking

File preview capabilities

Interactive mode selection cards

4.  Reporting System
Multiple export formats: TXT, JSON, CSV

Detailed metadata logging

Carving statistics and summaries

Organized output by file type

🚀 Installation
Prerequisites
Python 3.8 or higher

pip package manager

Step 1: Clone the Repository
bash
git clone https://github.com/yourusername/data-carver.git
cd data-carver
Step 2: Install Dependencies
bash
pip install -r requirements.txt
Dependencies
text
customtkinter>=5.2.0
pillow>=10.0.0
tqdm>=4.66.0
🎮 Usage
Launch the Application
bash
python main.py
Application Workflow
Home Page: Welcome screen with project overview

Mode Selection: Choose between Signature Carving or Fragmentation Analysis

Process Page:

Select input file/disk image

Choose output directory

Start carving process

Monitor progress in real-time

Command Line Interface (Alternative)
bash
# Signature Carving
python gui_interface.py signature

# Fragmentation Analysis  
python gui_interface.py fragmentation
🏗️ Project Architecture
Core Components
text
data-carver/
├── main.py                      # Application entry point
├── custom_home_ui.py            # Main GUI application class
├── carving_page.py              # Mode selection interface
├── carving_process_page.py      # Carving execution interface
├── gui_interface.py             # Legacy GUI (standalone)
├── modules/
│   ├── signature_carver.py      # Signature carving hub system
│   ├── fragmentation_carver.py  # Fragmentation analysis module
│   ├── report_generator.py      # Multi-format report generation
│   ├── signatures.py            # File signature database
│   └── carvers/                 # Specialist carving modules
│       ├── graphic_carver.py    # Graphics file recovery
│       ├── document_carver.py   # Document file recovery
│       ├── audio_carver.py      # Audio file recovery
│       ├── video_carver.py      # Video file recovery
│       ├── archive_carver.py    # Archive file recovery
│       └── advanced_*.py        # Deep scanning modules (L2-L5)
└── assets/                      # GUI assets (icons, images)
Carving Levels Supported
L0: Non-fragmented files with clear headers/footers

L1: Sequentially fragmented files

L2-L5: Advanced fragmentation with structural reconstruction

Filter-based carving: Target specific file types based on filename patterns

🔧 Technical Details
Signature Database
The tool maintains an extensive database of file signatures including:

Headers and footers for 20+ file formats

Minimum/maximum size validations

Custom validator functions for each format

Support for variable headers and complex structures

Smart Filtering System
Automatic file type detection from filenames (e.g., L1_Graphic.dd → graphic carving only)

Manual specialist selection

Batch processing with progress tracking

Performance Features
Parallel processing with ThreadPoolExecutor

Memory-mapped file I/O for large datasets

Progress bars with tqdm integration

Efficient byte scanning algorithms

📁 Output Structure
text
output_directory/
├── [file_type]_files/           # Organized by file type
│   ├── jpg_files/
│   ├── png_files/
│   ├── pdf_files/
│   └── ...
├── signature_report.txt         # Detailed carving log
├── signature_report.json        # Structured data export
├── signature_report.csv         # Tabular data export
└── fragmentation_report.*       # Fragmentation analysis reports
🧪 Testing
Test Files
The repository includes sample test files for validation:

test_data/ - Sample disk images and fragmented files

test_results/ - Expected output for verification

Running Tests
bash
python tests/test_carvers.py
python tests/test_gui.py
