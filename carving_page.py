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
        self.grid_rowconfigure((0, 2), weight=1)  # Top/Bottom padding rows
        self.grid_rowconfigure(1, weight=0)      # Content row

        # --- Content Container for Title and Cards ---
        main_content = ctk.CTkFrame(self, fg_color="transparent")
        main_content.grid(row=1, column=0, sticky="n", padx=50) # Sticky 'n' to keep it near the top of the middle row
        main_content.grid_columnconfigure(0, weight=1)

        # Main Title
        ctk.CTkLabel(
            main_content, 
            text="🛠️ Select Carving Mode", 
            font=title_font,
            text_color=LIGHT_TEXT,
        ).pack(pady=(20, 10))

        # Subtitle
        ctk.CTkLabel(
            main_content, 
            text="Choose the data recovery technique you wish to employ for your forensic analysis:", 
            font=subtitle_font,
            text_color=SUBTLE_TEXT,
        ).pack(pady=(0, 40))

        # Frame for the selection cards 
        card_container = ctk.CTkFrame(main_content, fg_color="transparent")
        card_container.pack(pady=20, padx=50)
        # Use uniform groups for padding and consistent width
        card_container.columnconfigure((0, 1), weight=1, uniform="group1")

        # Define the carving options, including a placeholder for a future mode
        # Added a third, currently disabled/WIP mode for a more realistic UI.
        modes = [
            ("Signature Carving", "Operational", "Recover files based on unique header and footer byte signatures (L0/L1).", "signature", "🔍"),
            ("Fragmentation Analysis", "Operational", "Advanced recovery by reassembling non-contiguous (L2-L5).", "fragmentation", "🧩")
        ]
        
        # Create a card for each mode
        for i, (title, status, description, mode_name, icon) in enumerate(modes):
            card = self.create_carving_card(
                card_container, 
                title, 
                description, 
                mode_name, 
                controller.launch_mode, 
                status,
                icon
            )
            card.grid(row=0, column=i, padx=30, sticky="nsew") # Increased padx

    # Modified to accept an icon argument
    def create_carving_card(self, parent, title, description, mode_name, command_func, status, icon):
        # Increased corner radius for a smoother look
        card_frame = ctk.CTkFrame(parent, fg_color=CARD_BG, corner_radius=18, border_color=ACCENT_BLUE, border_width=1)
        
        # Icon
        ctk.CTkLabel(
            card_frame, 
            text=icon, 
            font=ctk.CTkFont("Arial", 40), # Large icon
            text_color=ACCENT_BLUE,
        ).pack(pady=(20, 5))
        
        # Title & Status
        title_frame = ctk.CTkFrame(card_frame, fg_color="transparent")
        title_frame.pack(pady=(5, 5), padx=20, fill="x")
        
        ctk.CTkLabel(
            title_frame, 
            text=title, 
            font=ctk.CTkFont("Arial", 18, weight="bold"),
            text_color=LIGHT_TEXT, # Changed title color to white
            anchor="center"
        ).pack(side="top")

        # Status badge (moved below title for better flow)
        status_color = "#388E3C" if status == "Operational" else "#FBC02D"
        ctk.CTkLabel(
            title_frame,
            text=status,
            font=ctk.CTkFont("Arial", 11, weight="bold"),
            text_color=LIGHT_TEXT,
            fg_color=status_color,
            corner_radius=4,
            padx=7
        ).pack(side="top", pady=(5, 10))
        
        # Description
        ctk.CTkLabel(
            card_frame, 
            text=description, 
            font=ctk.CTkFont("Arial", 14),
            text_color=SUBTLE_TEXT,
            wraplength=300, # Increased wraplength
            justify="center"
        ).pack(pady=(5, 20), padx=30)
        
        # Button
        button = ctk.CTkButton(
            card_frame,
            text=f"Start {title.split()[0]}",
            command=lambda m=mode_name: command_func(m), 
            width=220, # Increased width
            height=45, # Increased height
            corner_radius=8, # Increased corner radius
            fg_color=ACCENT_BLUE,
            hover_color="#59A0FF",
            font=ctk.CTkFont("Arial", 15, weight="bold")
        )
        button.pack(pady=(0, 25))
        
        return card_frame