import tkinter as tk
from tkinter import filedialog, messagebox
import sys, os
from PIL import Image, ImageTk
# Imports kept the same
from modules.signature_carver import carve_by_signature
from modules.fragmentation_carver import carve_by_fragmentation
from modules.report_generator import generate_report

mode = sys.argv[1] if len(sys.argv) > 1 else None

# === Consistent Styling for Popups ===
POPUP_BG = "#F0F0F0"
BUTTON_PRIMARY_BG = "#3A82EE"
BUTTON_PRIMARY_FG = "white"
BUTTON_SECONDARY_BG = "#E0E0E0"
BUTTON_FONT = ("Segoe UI", 11, "bold")
TITLE_FONT = ("Segoe UI", 15, "bold")
LABEL_FONT = ("Segoe UI", 12)

def select(entry, is_file):
    path = filedialog.askopenfilename() if is_file else filedialog.askdirectory()
    if path:
        entry.delete(0, tk.END)
        entry.insert(0, path)

# ---------- Signature Mode with Welcome Screen ----------
if mode == 'signature':
    def open_signature_ui():
        welcome = tk.Tk()
        welcome.title("Signature Carving - Input File")
        welcome.geometry("500x350")
        welcome.configure(bg=POPUP_BG)
        
        # Centering the window (Added for better UX)
        welcome.update_idletasks()
        width = welcome.winfo_width()
        height = welcome.winfo_height()
        x = (welcome.winfo_screenwidth() // 2) - (width // 2)
        y = (welcome.winfo_screenheight() // 2) - (height // 2)
        welcome.geometry(f'{width}x{height}+{x}+{y}')
        
        ######################################################################
        try:
            # Replaced hardcoded image path with a check
            img = Image.open(os.path.join(os.path.dirname(__file__), "assets/signature.png"))
            img = img.resize((100, 100))
            photo = ImageTk.PhotoImage(img)
            lbl = tk.Label(welcome, image=photo, bg=POPUP_BG)
            lbl.image = photo
            lbl.pack(pady=10)
        except Exception:
            tk.Label(welcome, text="🔍 Signature Carver", font=TITLE_FONT, bg=POPUP_BG).pack(pady=10)

        tk.Label(welcome, text="Hello User! Choose your target disk image or file...", font=LABEL_FONT, bg=POPUP_BG).pack(pady=10)

        def open_input_dialog():
            input_file = filedialog.askopenfilename(title="Select Target File/Disk Image")
            if input_file:
                welcome.destroy()
                open_output_window(input_file, 'signature')

        tk.Button(welcome, text="Select Target File", command=open_input_dialog, font=BUTTON_FONT, bg=BUTTON_PRIMARY_BG, fg=BUTTON_PRIMARY_FG, width=20, relief=tk.FLAT).pack(pady=15)
        tk.Button(welcome, text="Cancel", command=welcome.destroy, font=BUTTON_FONT, bg=BUTTON_SECONDARY_BG, width=20, relief=tk.FLAT).pack()
        welcome.mainloop()

    def open_output_window(input_path, mode_name):
        output_win = tk.Tk()
        output_win.title(f"{mode_name.capitalize()} - Output Folder")
        output_win.geometry("400x250")
        output_win.configure(bg=POPUP_BG)
        
        # Centering the window
        output_win.update_idletasks()
        width = output_win.winfo_width()
        height = output_win.winfo_height()
        x = (output_win.winfo_screenwidth() // 2) - (width // 2)
        y = (output_win.winfo_screenheight() // 2) - (height // 2)
        output_win.geometry(f'{width}x{height}+{x}+{y}')


        tk.Label(output_win, text=f"Output for: {os.path.basename(input_path)}", font=LABEL_FONT, bg=POPUP_BG).pack(pady=(20, 5))
        tk.Label(output_win, text="Select Output Directory for Carved Files and Report", font=TITLE_FONT, bg=POPUP_BG).pack(pady=(0, 20))
        
        # Preview function remains largely the same, but using consistent fonts/colors
        def show_preview():
            try:
                preview = tk.Toplevel(output_win)
                preview.title(f"Preview: {os.path.basename(input_path)}")
                
                # Check if it's an image file for image preview
                is_image = False
                try:
                    Image.open(input_path)
                    is_image = True
                except:
                    pass
                
                if is_image:
                    img = Image.open(input_path)
                    img.thumbnail((400, 400))
                    photo = ImageTk.PhotoImage(img)
                    lbl = tk.Label(preview, image=photo, bg=POPUP_BG)
                    lbl.image = photo
                    lbl.pack(pady=10, padx=10)
                else:
                    with open(input_path, 'rb') as f:
                        content = f.read(2048)  # Read more content
                    text = tk.Text(preview, wrap="word", width=80, height=20, font=("Consolas", 10))
                    text.insert("1.0", content.decode('utf-8', errors='replace'))
                    text.pack(pady=10, padx=10)
                    
                tk.Label(preview, text=f"File: {os.path.basename(input_path)}", font=LABEL_FONT, bg=POPUP_BG).pack()
        
            except Exception as e:
                messagebox.showerror("Preview Error", f"Cannot show preview: {str(e)}")

        tk.Button(output_win, text="Preview Target File", command=show_preview, font=("Segoe UI", 10), bg=BUTTON_SECONDARY_BG, relief=tk.FLAT).pack(pady=5)
    
        def choose_and_run():
            output_path = filedialog.askdirectory(title="Select Output Folder")
            if output_path:
                output_win.destroy()
                if mode_name == 'signature':
                    run_carving_signature(input_path, output_path)
                elif mode_name == 'fragmentation':
                    run_carving_fragmentation(input_path, output_path)

        tk.Button(output_win, text="Start Carving (Select Output)", command=choose_and_run, font=BUTTON_FONT, bg=BUTTON_PRIMARY_BG, fg=BUTTON_PRIMARY_FG, width=25, relief=tk.FLAT).pack(pady=15)
        tk.Button(output_win, text="Cancel", command=output_win.destroy, font=BUTTON_FONT, bg=BUTTON_SECONDARY_BG, width=25, relief=tk.FLAT).pack()
        output_win.mainloop()

    def run_carving_signature(input_path, output_path):
        if not os.path.exists(input_path):
            messagebox.showerror("Error", "Input file not found!")
            return
        
        os.makedirs(output_path, exist_ok=True)
        
        # Show a progress message
        progress = tk.Toplevel()
        progress.title("Carving in Progress")
        tk.Label(progress, text="Processing... Please wait for the 'Done' message.", font=TITLE_FONT).pack(padx=30, pady=30)
        progress.update()
        
        try:
            os.makedirs(output_path, exist_ok=True)
            report = carve_by_signature(input_path, output_path)
            generate_report(report, os.path.join(output_path, "signature_report.txt"), formats=('txt', 'json', 'csv'), metadata={'carving_mode': 'signature'})
            progress.destroy()
            messagebox.showinfo("Done", f"✅ Signature carving complete!\nTotal items found: {len(report)}\nSaved in: {output_path}")
        except Exception as e:
            progress.destroy()
            messagebox.showerror("Carving Error", f"An error occurred during signature carving: {str(e)}")


    open_signature_ui()

# ---------- Fragmentation Mode with Welcome Screen ----------
elif mode == 'fragmentation': 
    def open_fragmentation_ui():
        welcome = tk.Tk()
        welcome.title("Fragmentation Analysis - Input File")
        welcome.geometry("500x350")
        welcome.configure(bg=POPUP_BG)
        
        # Centering the window
        welcome.update_idletasks()
        width = welcome.winfo_width()
        height = welcome.winfo_height()
        x = (welcome.winfo_screenwidth() // 2) - (width // 2)
        y = (welcome.winfo_screenheight() // 2) - (height // 2)
        welcome.geometry(f'{width}x{height}+{x}+{y}')

        ######################################################################
        try:
            # Replaced hardcoded image path with a check
            img = Image.open(os.path.join(os.path.dirname(__file__), "assets/fragmentation.png"))
            img = img.resize((100, 100))
            photo = ImageTk.PhotoImage(img)
            lbl = tk.Label(welcome, image=photo, bg=POPUP_BG)
            lbl.image = photo
            lbl.pack(pady=10)
        except Exception:
            tk.Label(welcome, text="🧩 Fragmentation Carver", font=TITLE_FONT, bg=POPUP_BG).pack(pady=10)

        tk.Label(welcome, text="Select your target disk image for advanced fragmentation analysis...", font=LABEL_FONT, bg=POPUP_BG).pack(pady=10)

        def open_input_dialog():
            input_file = filedialog.askopenfilename(title="Select Target File/Disk Image")
            if input_file:
                welcome.destroy()
                open_output_window(input_file, 'fragmentation')

        tk.Button(welcome, text="Select Target File", command=open_input_dialog, font=BUTTON_FONT, bg=BUTTON_PRIMARY_BG, fg=BUTTON_PRIMARY_FG, width=20, relief=tk.FLAT).pack(pady=15)
        tk.Button(welcome, text="Cancel", command=welcome.destroy, font=BUTTON_FONT, bg=BUTTON_SECONDARY_BG, width=20, relief=tk.FLAT).pack()
        welcome.mainloop()


    def run_carving_fragmentation(input_path, output_path):
        if not os.path.exists(input_path):
            messagebox.showerror("Error", "Input file not found!")
            return
        
        # Show a progress message
        progress = tk.Toplevel()
        progress.title("Carving in Progress")
        tk.Label(progress, text="Performing Fragmentation Analysis... Please wait.", font=TITLE_FONT).pack(padx=40, pady=40)
        progress.update()

        try:
            os.makedirs(output_path, exist_ok=True)
            # --- CALL THE NEW FRAGMENTATION CARVER ---
            report = carve_by_fragmentation(input_path, output_path)
            
            generate_report(report, os.path.join(output_path, "fragmentation_report.txt"), formats=('txt', 'json', 'csv'), metadata={'carving_mode': 'fragmentation'})
            progress.destroy()
            messagebox.showinfo("Done", f"✅ Fragmentation Analysis complete!\nTotal items found: {len(report)}\nSaved in: {output_path}")

        except Exception as e:
            progress.destroy()
            messagebox.showerror("Carving Error", f"An error occurred during fragmentation analysis: {str(e)}")

    # We reuse open_output_window as it is generic enough
    open_fragmentation_ui()