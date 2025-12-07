# carving_process_page.py (FIXED LOGIC AND IMPORTS)

import customtkinter as ctk
import tkinter as tk
from tkinter import filedialog, messagebox
import threading
import os
import sys

# --- CORE CARVING LOGIC IMPORTS (FIXED) ---
# Assuming your project structure places these files next to main.py or they are packaged correctly.
# If they are in a 'modules' folder relative to main.py, you would use:
# from modules.signature_carver import carve_by_signature
# from modules.fragmentation_carver import carve_by_fragmentation
# from modules.report_generator import generate_report

# Since the prompt structure is flat, we assume direct import and manage the system path for safety.
# A common pattern for managing imports in a complex file structure is to add the directory to the path.

# Let's import the actual functions (assuming a standard structure where these are accessible):
try:
    # Add the current working directory to the path to resolve sibling imports (like 'modules.')
    # This is a robust way to ensure the following imports work from a CustomTkinter context.
    sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
    
    # We must assume the original functions are correctly imported by the calling context
    # or that the functions are in the same directory as the module attempting the import.

    try:
        from modules.signature_carver import carve_by_signature
        CARVER_LOADED = True
    except ImportError as e:
        CARVER_LOADED = False
        print(f"CRITICAL IMPORT ERROR: Carving modules not found. Error: {e}")

    from modules.fragmentation_carver import carve_by_fragmentation
    from modules.report_generator import generate_report
    
    # Placeholder for status (optional, used if imports fail)
    CARVER_LOADED = True
except ImportError as e:
    CARVER_LOADED = False
    print(f"CRITICAL IMPORT ERROR: Carving modules not found. Error: {e}")


# === COLOR PALETTE ===
PRIMARY_BG = "#131826"       
ACCENT_BLUE = "#3A82EE"      
LIGHT_TEXT = "#FFFFFF"       
SUBTLE_TEXT = "#AAAAAA"      
CARD_BG = "#1A1E29"          


# =================================================================
# --- CARVING PROCESS PAGE CLASS (Screen 3) ---
# =================================================================
class CarvingProcessPage(ctk.CTkFrame):
# ... (init and helper methods like select_path, check_start_button_state, setup_mode remain the same) ...

    def __init__(self, parent, controller):
        super().__init__(parent, fg_color=PRIMARY_BG)
        self.controller = controller
        self.current_mode = None
        self.carver_report = []  # Store the actual report lines
        
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # --- Main Frame for Content ---
        self.main_frame = ctk.CTkFrame(self, fg_color="transparent")
        self.main_frame.grid(row=0, column=0, sticky="nsew", padx=100, pady=50)
        self.main_frame.grid_columnconfigure(0, weight=1)
        self.main_frame.grid_rowconfigure((0, 1, 2, 3), weight=0)

        # 1. Title
        self.title_label = ctk.CTkLabel(
            self.main_frame, 
            text="Carving Mode Initialized", 
            font=controller.title_font,
            text_color=LIGHT_TEXT,
        )
        self.title_label.pack(pady=(20, 10))
        
        # 2. Status Label
        self.status_label = ctk.CTkLabel(
            self.main_frame, 
            text="Select your input file and output directory to begin.", 
            font=controller.subtitle_font,
            text_color=SUBTLE_TEXT,
        )
        self.status_label.pack(pady=(0, 40))

        # 3. Input/Output Selection Frame
        self.selection_frame = ctk.CTkFrame(self.main_frame, fg_color=CARD_BG, corner_radius=12, width=600)
        self.selection_frame.pack(fill="x", pady=20, padx=50)
        self.selection_frame.grid_columnconfigure(0, weight=0) # Button column
        self.selection_frame.grid_columnconfigure(1, weight=1) # Entry column
        
        # --- Input File Selection ---
        ctk.CTkLabel(self.selection_frame, text="Target File:", text_color=LIGHT_TEXT, anchor="w").grid(row=0, column=0, padx=(30, 10), pady=15, sticky="w")
        
        self.input_entry = ctk.CTkEntry(self.selection_frame, placeholder_text="Path to disk image or input file...", width=400)
        self.input_entry.grid(row=0, column=1, padx=(0, 10), pady=15, sticky="ew")
        
        ctk.CTkButton(self.selection_frame, text="Browse", width=80, command=lambda: self.select_path(self.input_entry, is_file=True)).grid(row=0, column=2, padx=(0, 30), pady=15)
        
        # --- Output Folder Selection ---
        ctk.CTkLabel(self.selection_frame, text="Output Folder:", text_color=LIGHT_TEXT, anchor="w").grid(row=1, column=0, padx=(30, 10), pady=15, sticky="w")
        
        self.output_entry = ctk.CTkEntry(self.selection_frame, placeholder_text="Select directory to save carved files...", width=400)
        self.output_entry.grid(row=1, column=1, padx=(0, 10), pady=15, sticky="ew")
        
        ctk.CTkButton(self.selection_frame, text="Browse", width=80, command=lambda: self.select_path(self.output_entry, is_file=False)).grid(row=1, column=2, padx=(0, 30), pady=15)

        # 4. Action Button
        self.start_button = ctk.CTkButton(
            self.main_frame,
            text="Start Carving",
            command=self.start_carving_thread, 
            width=250,
            height=50, 
            corner_radius=8, 
            fg_color=ACCENT_BLUE,
            hover_color="#59A0FF",
            font=ctk.CTkFont("Arial", 16, weight="bold"),
            state="disabled" # Start disabled until paths are selected
        )
        self.start_button.pack(pady=(40, 20))
        
        # 5. Progress Bar and Status
        self.progress_bar = ctk.CTkProgressBar(self.main_frame, orientation="horizontal", width=500, mode="indeterminate")
        self.progress_bar.set(0)
        self.progress_bar.pack(pady=10)
        self.progress_bar.pack_forget() # Hide initially
    
    # ... (select_path, check_start_button_state, setup_mode, start_carving_thread remain the same) ...
    def select_path(self, entry_widget, is_file):
        """Opens dialog to select file or directory."""
        if is_file:
            path = filedialog.askopenfilename(title="Select Input File/Disk Image")
        else:
            path = filedialog.askdirectory(title="Select Output Folder")
            
        if path:
            entry_widget.delete(0, tk.END)
            entry_widget.insert(0, path)
            self.check_start_button_state()

    def check_start_button_state(self):
        """Enables the start button only if both paths are set."""
        input_path = self.input_entry.get()
        output_path = self.output_entry.get()
        
        if input_path and output_path:
            self.start_button.configure(state="normal")
        else:
            self.start_button.configure(state="disabled")

    def setup_mode(self, mode_name):
        """Initializes the page content based on the selected mode."""
        self.current_mode = mode_name
        
        title_map = {
            "signature": "Signature Carving",
            "fragmentation": "Fragmentation Analysis"
        }
        status_map = {
            "signature": "Searching for files based on header/footer signatures.",
            "fragmentation": "Reassembling fragmented documents using structural and pointer correction logic."
        }
        
        self.title_label.configure(text=f"🚀 {title_map.get(mode_name, 'Unknown Mode')}")
        self.status_label.configure(text=status_map.get(mode_name, 'Ready to begin processing.'))
        
        # Reset inputs and button state
        self.input_entry.delete(0, tk.END)
        self.output_entry.delete(0, tk.END)
        self.progress_bar.stop()
        self.progress_bar.pack_forget()
        self.check_start_button_state()
        self.controller.status.configure(text=f"Mode set to {mode_name.capitalize()}")
        
    def start_carving_thread(self):
        """Starts the carving process in a separate thread to keep the UI responsive."""
        input_path = self.input_entry.get()
        output_path = self.output_entry.get()
        mode = self.current_mode
        
        if not input_path or not output_path:
            messagebox.showerror("Error", "Please select both the input file and output folder.")
            return

        # UI feedback for starting
        self.start_button.configure(state="disabled", text="Carving...")
        self.progress_bar.pack(pady=10)
        self.progress_bar.start()
        self.controller.status.configure(text=f"Running {mode} process on {os.path.basename(input_path)}...")

        # Start the heavy lifting in a new thread
        threading.Thread(target=self.run_carving, args=(input_path, output_path, mode), daemon=True).start()

    def run_carving(self, input_path, output_path, mode):
        """
        Executes the file carving logic. Run in a separate thread. (MODIFIED)
        """
        self.carver_report = []
        report_mode = ""
        report_filename = ""
    
        try:
            if not CARVER_LOADED:
                raise Exception("Carving modules failed to load. Cannot proceed with carving.")

        # --- ADDED: Extract file_type_filter from filename ---
            file_type_filter = None
            try:
                base_name = os.path.basename(input_path)
                parts = base_name.split('_')
                if len(parts) > 1:
                    file_type_filter = parts[1].split('.')[0]
                    print(f"Detected file type from filename: {file_type_filter}")
            except Exception:
                print("Could not detect file type from filename. Running all carvers.")
        
            if mode == 'signature':
                # Pass file_type_filter to the carver
                self.carver_report = carve_by_signature(input_path, output_path, file_type_filter=file_type_filter)
                report_mode = "Signature Carving"
                report_filename = "signature_report"
            
            elif mode == 'fragmentation':
                self.carver_report = carve_by_fragmentation(input_path, output_path)
                report_mode = "Fragmentation Analysis"
                report_filename = "fragmentation_report"

            # 1. Generate the report files (txt, json, csv)
            generated_files = generate_report(
                self.carver_report, 
                os.path.join(output_path, report_filename), 
                formats=('txt', 'json', 'csv'), 
                metadata={'carving_mode': mode, 'input_file': os.path.basename(input_path)}
            )
        
            # 2. Use TKinter's after method to safely update the UI from the thread
            self.after(0, lambda: self.finish_carving(
                len(self.carver_report), 
                output_path, 
                os.path.basename(generated_files[0]), # Pass the primary report filename
                report_mode
            ))

        except Exception as e:
            # Safely report the error back to the main thread
            self.after(0, lambda: self.error_carving(str(e)))
        
    def finish_carving(self, report_len, output_path, report_filename, report_mode):
        """Updates the UI upon successful completion."""
        self.progress_bar.stop()
        self.progress_bar.pack_forget()
        self.start_button.configure(state="normal", text="Start Carving")
        self.controller.status.configure(text=f"✅ {report_mode} Complete. {report_len} items found.")
        
        messagebox.showinfo(
            "Carving Complete", 
            f"Successfully finished {report_mode}!\n"
            f"Total files recovered: {report_len}\n"
            f"Report saved to: {os.path.join(output_path, report_filename)}"
        )
        self.title_label.configure(text=f"✅ {report_mode} Complete")
        self.status_label.configure(text=f"Files and report saved in: {output_path}")

    def error_carving(self, error_message):
        """Updates the UI upon failure."""
        self.progress_bar.stop()
        self.progress_bar.pack_forget()
        self.start_button.configure(state="normal", text="Start Carving")
        self.controller.status.configure(text="❌ Carving Failed")
        messagebox.showerror("Error", f"Carving failed: {error_message}")