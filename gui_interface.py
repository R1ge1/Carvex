import tkinter as tk
from tkinter import filedialog, messagebox
import sys, os
from PIL import Image, ImageTk

# Make sure the module imports are correct
from modules.signature_carver import carve_by_signature
from modules.report_generator import generate_report

mode = sys.argv[1] if len(sys.argv) > 1 else None

# ---------- Signature Mode with Welcome Screen ----------
if mode == 'signature':
    def open_signature_ui():
        welcome = tk.Tk()
        welcome.title("Browse for the file")
        welcome.geometry("500x300")
        welcome.configure(bg="white")
        
        try:
            img = Image.open("assets/signature.png")
            img = img.resize((100, 100))
            photo = ImageTk.PhotoImage(img)
            lbl = tk.Label(welcome, image=photo, bg='white')
            lbl.image = photo
            lbl.pack(pady=10)
        except Exception as e:
            print("Image load error:", e)

        tk.Label(welcome, text="Hello User! Choose your target file...", font=("Segoe UI", 14), bg="white").pack(pady=10)

        def open_input_dialog():
            input_file = filedialog.askopenfilename(title="Select Input File")
            if input_file:
                welcome.destroy()
                open_output_window(input_file)

        tk.Button(welcome, text="Browse", command=open_input_dialog, font=("Segoe UI", 11), bg="#dff0d8").pack(pady=5)
        tk.Button(welcome, text="Cancel", command=welcome.destroy, font=("Segoe UI", 11), bg="#f2dede").pack()
        welcome.mainloop()

    def open_output_window(input_path):
        output_win = tk.Tk()
        output_win.title("Select Output Folder")
        output_win.geometry("400x200")
        output_win.configure(bg="white")

        tk.Label(output_win, text="Select Output Directory", font=("Helvetica", 13), bg="white").pack(pady=20)
        
        def show_preview():
            try:
                preview = tk.Toplevel()
                preview.title("File Preview")
                
                # Image preview
                try:
                    img = Image.open(input_path)
                    img.thumbnail((400, 400))
                    photo = ImageTk.PhotoImage(img)
                    lbl = tk.Label(preview, image=photo)
                    lbl.image = photo
                    lbl.pack()
                except:
                    # Text preview for non-image files
                    with open(input_path, 'rb') as f:
                        content = f.read(1024)  # First 1KB
                    text = tk.Text(preview, wrap="word", width=80, height=20)
                    text.insert("1.0", content.decode('utf-8', errors='replace'))
                    text.pack()

                tk.Label(preview, text=f"Preview of: {os.path.basename(input_path)}").pack()
        
            except Exception as e:
                messagebox.showerror("Preview Error", f"Cannot show preview: {str(e)}")

        tk.Button(output_win, text="Preview File", command=show_preview).pack(pady=5)
    
        def choose_and_run():
            output_path = filedialog.askdirectory(title="Select Output Folder")
            if output_path:
                output_win.destroy()
                run_carving_signature(input_path, output_path)

        tk.Button(output_win, text="Browse", command=choose_and_run, font=("Segoe UI", 11), bg="#d9edf7").pack(pady=5)
        tk.Button(output_win, text="Cancel", command=output_win.destroy, font=("Segoe UI", 11), bg="#f2dede").pack()
        output_win.mainloop()

    # --- THIS FUNCTION HAS BEEN UPDATED ---
    def run_carving_signature(input_path, output_path):
        if not os.path.exists(input_path):
            messagebox.showerror("Error", "Input file not found!")
            return
            
        os.makedirs(output_path, exist_ok=True)
        
        # --- LOGIC TO DETECT FILE TYPE FROM FILENAME ---
        file_type_filter = None
        try:
            # Get the filename, e.g., "L1_Graphic.dd"
            base_name = os.path.basename(input_path)
            # Split by '_' -> ["L1", "Graphic.dd"]
            parts = base_name.split('_')
            if len(parts) > 1:
                # Get the second part and remove the extension -> "Graphic"
                file_type_filter = parts[1].split('.')[0]
                print(f"Detected file type from filename: {file_type_filter}")
        except Exception:
            # If parsing fails, do nothing; the hub will run all carvers by default
            print("Could not detect file type from filename. Running all carvers.")
            
        # 1. Run the carver, now passing the detected filter
        report_data = carve_by_signature(input_path, output_path, file_type_filter=file_type_filter)
        
        # 2. Check if the carver found anything before generating a report
        if not report_data:
            messagebox.showinfo("Done", "Carving complete, but no files were found.")
            return
            
        # 3. Generate multiple report formats using a base name
        report_base_path = os.path.join(output_path, "carving_report")
        generate_report(report_data, report_base_path, formats=('txt', 'json'))
        
        messagebox.showinfo("Done", f"✅ Signature carving complete!\nReports saved in: {output_path}")

    open_signature_ui()