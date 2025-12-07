import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from PIL import Image, ImageTk
import os
import subprocess
import sys

class CarvingApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Advanced File Carver")
        self.geometry("900x700")
        self.configure(bg="#f5f5f5")
        
        # Configure styles
        self.style = ttk.Style()
        self.style.configure('TButton', font=('Helvetica', 10), padding=6)
        self.style.configure('Title.TLabel', font=('Helvetica', 18, 'bold'))
        self.style.configure('Status.TLabel', font=('Helvetica', 10), relief="sunken")
        
        self.create_widgets()
        self.setup_menu()

    def create_widgets(self):
        # Header
        ttk.Label(self, text="Advanced File Carving Tool", 
                 style='Title.TLabel').pack(pady=20)
        
        # Mode selection
        mode_frame = ttk.Frame(self)
        mode_frame.pack(pady=20, padx=20, fill="both", expand=True)
        
        modes = [
            ("Signature Carving", "signature", "assets/signature.png"), #add here for more buttons :3
        ]
        
        for idx, (text, mode, img_path) in enumerate(modes):
            frame = ttk.Frame(mode_frame)
            frame.grid(row=0, column=idx, padx=15, sticky="nsew")
            
            try:
                img = Image.open(img_path)
                img = img.resize((120, 120), Image.Resampling.LANCZOS)
                photo = ImageTk.PhotoImage(img)
                
                btn = ttk.Button(
                    frame,
                    image=photo,
                    text=text,
                    compound="top",
                    command=lambda m=mode: self.launch_mode(m)
                )
                btn.image = photo
                btn.pack(pady=5)
            except Exception as e:
                print(f"Image error: {e}")
                ttk.Button(frame, text=text, 
                          command=lambda m=mode: self.launch_mode(m)).pack()
        
        # Status bar
        self.status = ttk.Label(self, text="Ready", style='Status.TLabel')
        self.status.pack(fill="x", side="bottom", pady=5)

    def setup_menu(self):
        menubar = tk.Menu(self)
        
        # File menu
        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="Exit", command=self.quit)
        menubar.add_cascade(label="File", menu=file_menu)
        
        # Help menu
        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label="About", command=self.show_about)
        menubar.add_cascade(label="Help", menu=help_menu)
        
        self.config(menu=menubar)

    def launch_mode(self, mode):
        self.status.config(text=f"Starting {mode} mode...")
        self.update()
        
        try:
            subprocess.Popen([sys.executable, "gui_interface.py", mode])
            self.status.config(text=f"{mode.capitalize()} mode launched")
        except Exception as e:
            messagebox.showerror("Error", f"Failed to start {mode} mode:\n{str(e)}")
            self.status.config(text="Ready")

    def show_about(self):
        about_text = (
            "Advanced File Carver v2.0\n\n"
            "Supports:\n"
            "- Signature-based carving\n"
            "- Fragmentation analysis\n"
            "- Hash-based recovery\n\n"
            "Supports multiple file formats including:\n"
            "JPG, PNG, PDF, ZIP, DOCX, EXE, MP3"
        )
        messagebox.showinfo("About", about_text)

if __name__ == "__main__":
    try:
        app = CarvingApp()
        app.mainloop()
    except Exception as e:
        messagebox.showerror("Fatal Error", f"Application failed to start:\n{str(e)}")