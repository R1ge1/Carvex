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
