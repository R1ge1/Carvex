# custom_home_ui.py (MODIFIED)

import customtkinter as ctk
from tkinter import messagebox
import tkinter as tk  
import subprocess
import sys
# --- NEW IMPORT ---
from carving_process_page import CarvingProcessPage 

# Import the existing page from the separate file
from carving_page import CarvingSelectionPage 

# === COLOR PALETTE BASED ON THE IMAGE ===
PRIMARY_BG = "#131826"       # Darkest Navy Blue for background
ACCENT_BLUE = "#3A82EE"      # Vibrant Blue for the button and highlights
LIGHT_TEXT = "#FFFFFF"       # White text for main headings
SUBTLE_TEXT = "#AAAAAA"      # Light gray for subtitles
MENU_BG = "#1A1E29"          # Slightly different shade for the top bar

# === CtK Global Configuration ===
ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue") 


# =================================================================
# --- HOMEPAGE CLASS (Screen 1) ---
# ... (HomePage class remains unchanged)
# =================================================================
class HomePage(ctk.CTkFrame):
# ... (contents remain the same)
    """The landing page with the main headline and CTA."""
    def __init__(self, parent, controller):
        super().__init__(parent, fg_color=PRIMARY_BG)
        self.controller = controller

        # Pass controller fonts through
        title_font = controller.title_font
        subtitle_font = controller.subtitle_font
        
        inner_content_frame = ctk.CTkFrame(self, fg_color=PRIMARY_BG)
        inner_content_frame.pack(expand=True, fill="both", padx=100, pady=50)
        inner_content_frame.grid_columnconfigure(0, weight=1) 
        inner_content_frame.grid_columnconfigure(1, weight=1) 
        
        # === LEFT SIDE: HEADLINE AND CALL TO ACTION (CTA) ===
        headline_frame = ctk.CTkFrame(inner_content_frame, fg_color="transparent")
        headline_frame.grid(row=0, column=0, sticky="nw", padx=(0, 40)) 
        
        # Large Title
        ctk.CTkLabel(
            headline_frame, 
            text="DATA\nCARVING\nTOOL", 
            font=title_font,
            text_color=LIGHT_TEXT,
            anchor="w",
            justify="left"
        ).pack(pady=(20, 10))

        # Subtitle
        ctk.CTkLabel(
            headline_frame, 
            text="Effortlessly extract and recover\ndata from storage devices", 
            font=subtitle_font,
            text_color=SUBTLE_TEXT,
            wraplength=500,
            anchor="w",
            justify="left"
        ).pack(pady=(10, 40))

        # Call to Action Button (GET STARTED) - Switches to CarvingSelectionPage
        ctk.CTkButton(
            headline_frame,
            text="GET STARTED",
            # Command to switch to the imported page class
            command=lambda: controller.show_frame("CarvingSelectionPage"), 
            width=180,
            height=50, 
            corner_radius=6, 
            fg_color=ACCENT_BLUE,
            hover_color="#59A0FF",
            font=ctk.CTkFont("Arial", 16, weight="bold")
        ).pack(pady=(10, 0), anchor="w")
        
        # === RIGHT SIDE: Placeholder for the graphic ===
        placeholder_frame = ctk.CTkFrame(inner_content_frame, fg_color="transparent")
        placeholder_frame.grid(row=0, column=1, sticky="nsew")


# =================================================================
# --- MAIN APPLICATION CLASS (The Window) ---
# =================================================================
class CarvingApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Data Carver") 
        self.geometry("1200x750") 
        self.configure(fg_color=PRIMARY_BG)

        # FONT DEFINITIONS (Needed by all pages)
        self.primary_font = ctk.CTkFont(family="Arial", size=18)
        self.title_font = ctk.CTkFont(family="Arial", size=60, weight="bold") 
        self.subtitle_font = ctk.CTkFont(family="Arial", size=20)
        self.menu_font = ctk.CTkFont(family="Arial", size=15)
        
        # Configure grid for expansion: Header, Content Container, Footer
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=0) 
        self.grid_rowconfigure(1, weight=1) 
        self.grid_rowconfigure(2, weight=0) 
        
        self.setup_header_and_footer()
        self.setup_menu()
        self.setup_page_manager()

        self.show_frame("HomePage")
        
    def setup_page_manager(self):
        # Container frame for all the pages
        container = ctk.CTkFrame(self, fg_color=PRIMARY_BG)
        container.grid(row=1, column=0, sticky="nsew")
        container.grid_rowconfigure(0, weight=1)
        container.grid_columnconfigure(0, weight=1)
        
        self.frames = {}
        
        # List of all pages in the app (NOW INCLUDES CarvingProcessPage)
        for F in (HomePage, CarvingSelectionPage, CarvingProcessPage):
            page_name = F.__name__
            frame = F(parent=container, controller=self)
            
            self.frames[page_name] = frame
            frame.grid(row=0, column=0, sticky="nsew") 
        
    def show_frame(self, page_name):
        '''Shows a specified page frame, hiding all others.'''
        frame = self.frames[page_name]
        frame.tkraise() 
        self.status.configure(text="Ready")
        
    def setup_header_and_footer(self):
        # --- 1. Top Navigation/Header Area ---
        header_frame = ctk.CTkFrame(self, fg_color=MENU_BG, corner_radius=0, height=80)
        header_frame.grid(row=0, column=0, sticky="new")
        header_frame.columnconfigure(0, weight=1) 
        
        # Logo/Tool Name
        ctk.CTkLabel(
            header_frame, 
            text="DataCarver", 
            font=ctk.CTkFont("Arial", 22, weight="bold"),
            text_color=LIGHT_TEXT,
            anchor="w"
        ).grid(row=0, column=0, padx=50, pady=20, sticky="w")
        
        # Navigation Items 
        nav_items = [
            ("Home", lambda: self.show_frame("HomePage")), 
            ("Features", self.show_features_popup), 
            ("Help", self.show_about),
        ]
        
        nav_frame = ctk.CTkFrame(header_frame, fg_color="transparent")
        nav_frame.grid(row=0, column=1, sticky="e", padx=50) 
        
        for i, (text, command) in enumerate(nav_items):
             ctk.CTkButton(
                 nav_frame,
                 text=text,
                 command=command,
                 fg_color="transparent",
                 hover_color=MENU_BG, 
                 text_color=SUBTLE_TEXT,
                 font=self.menu_font
             ).grid(row=0, column=i, padx=10)
        
        # --- 3. Status Bar (Footer) ---
        self.status = ctk.CTkLabel(
            self, 
            text="Ready", 
            font=ctk.CTkFont(family="Arial", size=11), 
            text_color="#DDDDDD",
            fg_color=MENU_BG, 
            height=30,
            corner_radius=0
        )
        self.status.grid(row=2, column=0, sticky="ew")

    # --- Auxiliary Functions ---

    def setup_menu(self):
        menubar = tk.Menu(self)
        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="Home", command=lambda: self.show_frame("HomePage"))
        file_menu.add_command(label="Carving Modes", command=lambda: self.show_frame("CarvingSelectionPage"))
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.quit)
        menubar.add_cascade(label="File", menu=file_menu)
        self.config(menu=menubar)

    def show_features_popup(self):
        feature_text = (
            "Supported Carving Types:\n\n"
            "• Signature Carving: (Operational)\n"
            "• Fragmentation Analysis: (Operational)\n"
        )
        messagebox.showinfo("Features", feature_text)

   # --- Inside the class CarvingApp ---

    def launch_mode(self, mode):
        # This function is called by buttons on the CarvingSelectionPage
        if mode not in ["signature", "fragmentation"]:
            messagebox.showerror("Invalid Mode", f"The mode '{mode}' is not recognized.")
            return

        # --- MODIFICATION: Switch to the interactive process page ---
        self.status.configure(text=f"Initializing {mode} mode...")
        
        # 1. Get the process page instance
        process_page = self.frames["CarvingProcessPage"]
        
        # 2. Setup the page content for the selected mode
        process_page.setup_mode(mode)
        
        # 3. Switch the view to the process page
        self.show_frame("CarvingProcessPage")
        
        # NOTE: The execution logic is now self-contained in CarvingProcessPage.run_carving
        # The 'subprocess.Popen' call is removed, making the app single-window.

    def show_about(self):
        about_text = (
            "Data Carver Tool v2.2\n\n"
            "Forensic Grade Data Recovery Tool.\n"
            "A project built using CustomTkinter.\n"
        )
        messagebox.showinfo("About", about_text)


if __name__ == "__main__":
    try:
        app = CarvingApp()
        app.mainloop()
    except Exception as e:
        messagebox.showerror("Fatal Error", f"Application failed to start:\n{str(e)}")