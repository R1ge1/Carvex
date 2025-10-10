import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext
import os
import re
import uuid
import json
from datetime import datetime

# ------------------- File Signatures -------------------
FILE_SIGNATURES = {
    "mp3": (b"ID3", None),
    "wav": (b"RIFF", b"WAVE"),
    "au": (b".snd", None),
    "wma": (b"\x30\x26\xb2\x75\x8e\x66\xcf\x11", None),
}

# ------------------- Report Generator -------------------
def generate_report(info_lines, output_path, formats=('txt', 'json')):
    if not info_lines:
        raise ValueError("No carved files found")

    base_path = os.path.splitext(output_path)[0]
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)

    generated_files = []

    # Text report
    if 'txt' in formats:
        txt_path = f"{base_path}.txt"
        with open(txt_path, 'w', encoding='utf-8') as f:
            f.write(f"{'='*40}\nFILE CARVING REPORT\n{'='*40}\n")
            f.write(f"Generated: {timestamp}\n")
            f.write(f"Total Carved Files: {len(info_lines)}\n\n")
            for line in info_lines:
                f.write(f"- {line}\n")
        generated_files.append(txt_path)

    # JSON report
    if 'json' in formats:
        json_path = f"{base_path}.json"
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump({
                "metadata": {
                    "timestamp": timestamp,
                    "tool": "Audio File Carver",
                    "items_found": len(info_lines)
                },
                "results": info_lines
            }, f, indent=2)
        generated_files.append(json_path)

    return generated_files

# ------------------- History Tracker -------------------
def update_history(output_dir, info_lines):
    history_file = os.path.join(output_dir, "carving_history.json")
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    if os.path.exists(history_file):
        with open(history_file, 'r', encoding='utf-8') as f:
            history = json.load(f)
    else:
        history = []

    history.append({
        "timestamp": timestamp,
        "files": info_lines
    })

    with open(history_file, 'w', encoding='utf-8') as f:
        json.dump(history, f, indent=2)

    return history_file

# ------------------- File Carving (Strict Single File) -------------------
def carve_selected_audio(input_file, output_dir, log_widget):
    """
    Carve only the selected file and recover audio data signatures within it.
    """
    carved_files = []
    carved_count = 0
    base_name = os.path.splitext(os.path.basename(input_file))[0]

    try:
        with open(input_file, "rb") as f:
            data = f.read()
    except Exception as e:
        messagebox.showerror("Read Error", f"Failed to read input file:\n{e}")
        return

    # Scan only inside this file (no directory loop)
    for filetype, (header, footer) in FILE_SIGNATURES.items():
        log_widget.insert(tk.END, f"[*] Scanning for {filetype.upper()} inside {base_name}...\n")
        log_widget.see(tk.END)

        for i, match in enumerate(re.finditer(re.escape(header), data)):
            start = match.start()
            if footer:
                end_match = re.search(re.escape(footer), data[start:])
                if not end_match:
                    continue
                end = start + end_match.end()
            else:
                # Limit extraction to max 10 MB if no footer
                end = min(start + 10 * 1024 * 1024, len(data))

            carved_data = data[start:end]
            carved_name = f"{base_name}_{filetype}_{carved_count+1}_{uuid.uuid4().hex[:6]}.{filetype}"
            carved_path = os.path.join(output_dir, carved_name)

            try:
                with open(carved_path, "wb") as out:
                    out.write(carved_data)
                carved_files.append(carved_name)
                carved_count += 1
                log_widget.insert(tk.END, f"[+] Recovered {carved_name}\n")
                log_widget.see(tk.END)
            except Exception as e:
                log_widget.insert(tk.END, f"[!] Failed to write {carved_name}: {e}\n")

    if carved_files:
        log_widget.insert(tk.END, f"\n[✓] Carving complete. {carved_count} audio file(s) recovered.\n")
        log_widget.see(tk.END)
        report_files = generate_report(carved_files, os.path.join(output_dir, f"{base_name}_report"))
        log_widget.insert(tk.END, f"[📄] Report generated: {', '.join(os.path.basename(r) for r in report_files)}\n")
        history_file = update_history(output_dir, carved_files)
        log_widget.insert(tk.END, f"[📜] History updated: {os.path.basename(history_file)}\n")
    else:
        log_widget.insert(tk.END, "\n[!] No recoverable audio signatures found in the selected file.\n")

# ------------------- GUI -------------------
class DataCarverGUI:
    def __init__(self, master):
        self.master = master
        master.title("🎧 Audio File Carver (Single File Mode)")
        master.geometry("850x650")
        master.configure(bg="#1e1e2f")

        tk.Label(master, text="Automatic Audio File Carver", font=("Helvetica", 22, "bold"), fg="white", bg="#1e1e2f").pack(pady=20)

        # Input file selector
        input_frame = tk.Frame(master, bg="#2e2e3e", bd=2, relief="groove")
        input_frame.pack(fill="x", padx=20, pady=10)
        tk.Label(input_frame, text="Input File (.dd / .img / .bin):", fg="white", bg="#2e2e3e", font=("Arial", 12)).pack(anchor="w", padx=10, pady=5)
        self.input_entry = tk.Entry(input_frame, width=70, font=("Arial", 12))
        self.input_entry.pack(side="left", padx=10, pady=5, fill="x", expand=True)
        tk.Button(input_frame, text="Browse", command=self.browse_input, bg="#4caf50", fg="white").pack(side="right", padx=10, pady=5)

        # Output folder selector
        output_frame = tk.Frame(master, bg="#2e2e3e", bd=2, relief="groove")
        output_frame.pack(fill="x", padx=20, pady=10)
        tk.Label(output_frame, text="Output Folder:", fg="white", bg="#2e2e3e", font=("Arial", 12)).pack(anchor="w", padx=10, pady=5)
        self.output_entry = tk.Entry(output_frame, width=70, font=("Arial", 12))
        self.output_entry.pack(side="left", padx=10, pady=5, fill="x", expand=True)
        tk.Button(output_frame, text="Browse", command=self.browse_output, bg="#4caf50", fg="white").pack(side="right", padx=10, pady=5)

        # Start button
        tk.Button(master, text="Start Carving", command=self.start_carving, bg="#2196f3", fg="white", font=("Arial", 14, "bold")).pack(pady=10)

        # View history button
        tk.Button(master, text="View History", command=self.view_history, bg="#ff9800", fg="white", font=("Arial", 12, "bold")).pack(pady=5)

        # Log display
        self.log_text = scrolledtext.ScrolledText(master, width=100, height=20, font=("Courier", 11), bg="#1e1e2f", fg="#ffffff", insertbackground="white")
        self.log_text.pack(padx=20, pady=10)

    def browse_input(self):
        file = filedialog.askopenfilename(title="Select Input File", filetypes=[("All Files", "*.*")])
        if file:
            self.input_entry.delete(0, tk.END)
            self.input_entry.insert(0, file)

    def browse_output(self):
        folder = filedialog.askdirectory(title="Select Output Folder")
        if folder:
            self.output_entry.delete(0, tk.END)
            self.output_entry.insert(0, folder)

    def start_carving(self):
        input_file = self.input_entry.get()
        output_dir = self.output_entry.get()

        if not input_file or not os.path.isfile(input_file):
            messagebox.showerror("Error", "Select a valid input file!")
            return
        if not output_dir or not os.path.exists(output_dir):
            messagebox.showerror("Error", "Select a valid output folder!")
            return

        self.log_text.insert(tk.END, f"\n[→] Starting carving for file: {os.path.basename(input_file)}\n")
        self.log_text.see(tk.END)
        carve_selected_audio(input_file, output_dir, self.log_text)

    def view_history(self):
        output_dir = self.output_entry.get()
        history_file = os.path.join(output_dir, "carving_history.json")
        if os.path.exists(history_file):
            with open(history_file, "r", encoding="utf-8") as f:
                history = json.load(f)
            self.log_text.insert(tk.END, "\n[📜] Carving History:\n")
            for h in history:
                self.log_text.insert(tk.END, f"{h['timestamp']} → {len(h['files'])} files: {', '.join(h['files'])}\n")
            self.log_text.see(tk.END)
        else:
            messagebox.showinfo("Info", "No carving history found.")

# ------------------- Main -------------------
if __name__ == "__main__":
    root = tk.Tk()
    app = DataCarverGUI(root)
    root.mainloop()
