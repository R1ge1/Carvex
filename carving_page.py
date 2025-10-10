# carving_page.py

import customtkinter as ctk

# === COLOR PALETTE (Required for consistent styling) ===
PRIMARY_BG = "#131826"       
ACCENT_BLUE = "#3A82EE"      
LIGHT_TEXT = "#FFFFFF"       
SUBTLE_TEXT = "#AAAAAA"      
CARD_BG = "#1A1E29"          


# =================================================================
# --- CARVING SELECTION PAGE CLASS (Screen 2) ---
# =================================================================
class CarvingSelectionPage(ctk.CTkFrame):
    """A dedicated page for selecting the type of data carving to perform."""
    def __init__(self, parent, controller):
        super().__init__(parent, fg_color=PRIMARY_BG)
        self.controller = controller
        
        # Use fonts passed from the main controller
        title_font = controller.title_font
        subtitle_font = controller.subtitle_font

        # Configure grid for centering content
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)  
        self.grid_rowconfigure(1, weight=0)  
        self.grid_rowconfigure(2, weight=1)  

        # --- Content Container for Title and Cards ---
        main_content = ctk.CTkFrame(self, fg_color="transparent")
        main_content.grid(row=1, column=0, sticky="nsew", padx=50)
        main_content.grid_columnconfigure(0, weight=1)

        # Main Title
        ctk.CTkLabel(
            main_content, 
            text="Select Carving Mode", 
            font=title_font,
            text_color=LIGHT_TEXT,
        ).pack(pady=(20, 10))

        # Subtitle
        ctk.CTkLabel(
            main_content, 
            text="Choose the data recovery technique you wish to employ:", 
            font=subtitle_font,
            text_color=SUBTLE_TEXT,
        ).pack(pady=(0, 40))

        # Frame for the three selection cards 
        card_container = ctk.CTkFrame(main_content, fg_color="transparent")
        card_container.pack(pady=20, padx=50)
        card_container.columnconfigure((0, 1, 2), weight=1, uniform="group1")

        # Define the three carving options
        modes = [
            ("Signature Carving", "Operational", "Recover files based on unique header and footer byte signatures.", "signature"),
            ("Fragmentation Analysis", "WIP", "Advanced recovery by reconstructing fragmented files across a disk.", "fragmentation"),
            ("Hash-Based Recovery", "WIP", "Identify and recover known files by matching their cryptographic hash.", "hash")
        ]
        
        # Create a card for each mode
        for i, (title, status, description, mode_name) in enumerate(modes):
            card = self.create_carving_card(
                card_container, 
                title, 
                description, 
                mode_name, 
                controller.launch_mode, # Call the launch_mode method from the main app
                status
            )
            card.grid(row=0, column=i, padx=20, sticky="nsew")

    def create_carving_card(self, parent, title, description, mode_name, command_func, status):
        card_frame = ctk.CTkFrame(parent, fg_color=CARD_BG, corner_radius=12)
        
        # Title & Status
        title_frame = ctk.CTkFrame(card_frame, fg_color="transparent")
        title_frame.pack(pady=(20, 5), padx=20, fill="x")
        
        ctk.CTkLabel(
            title_frame, 
            text=title, 
            font=ctk.CTkFont("Arial", 18, weight="bold"),
            text_color=ACCENT_BLUE,
            anchor="w"
        ).pack(side="left")

        # Status badge
        status_color = "#388E3C" if status == "Operational" else "#FBC02D"
        ctk.CTkLabel(
            title_frame,
            text=status,
            font=ctk.CTkFont("Arial", 11, weight="bold"),
            text_color=LIGHT_TEXT,
            fg_color=status_color,
            corner_radius=4,
            padx=7
        ).pack(side="right")
        
        # Description
        ctk.CTkLabel(
            card_frame, 
            text=description, 
            font=ctk.CTkFont("Arial", 14),
            text_color=SUBTLE_TEXT,
            wraplength=250,
            justify="center"
        ).pack(pady=(5, 15), padx=20)
        
        # Button
        button = ctk.CTkButton(
            card_frame,
            text=f"Start {title.split()[0]}",
            command=lambda m=mode_name: command_func(m), 
            width=200,
            height=40, 
            corner_radius=6, 
            fg_color=ACCENT_BLUE,
            hover_color="#59A0FF",
            font=ctk.CTkFont("Arial", 14, weight="bold")
        )
        button.pack(pady=(0, 20))
        
        return card_frame