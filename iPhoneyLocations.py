import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext
import sqlite3
import os
import folium
from datetime import datetime
import webbrowser
import sys

# Core Data timestamp offset
CORE_DATA_OFFSET = 978307200

def convert_timestamp(ts):
    if ts is None:
        return "N/A"
    try:
        unix_ts = ts + CORE_DATA_OFFSET
        return datetime.utcfromtimestamp(unix_ts).strftime('%Y-%m-%d %H:%M:%S UTC')
    except Exception:
        return str(ts)

def get_location_shifts(db_path, log_callback):
    if not os.path.exists(db_path):
        log_callback(f"Error: Database not found: {db_path}\n")
        return []

    try:
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        log_callback(f"Scanning database: {os.path.basename(db_path)}...\n")

        query = """
        SELECT 
            A.ZFILENAME,
            A.ZLATITUDE AS CurrentLat,
            A.ZLONGITUDE AS CurrentLon,
            A.ZMODIFICATIONDATE AS DateModified,
            E.ZLATITUDE AS OriginalLat,
            E.ZLONGITUDE AS OriginalLon,
            E.ZDATECREATED AS OriginalDateCreated
        FROM ZASSET A
        JOIN ZEXTENDEDATTRIBUTES E ON A.ZEXTENDEDATTRIBUTES = E.Z_PK
        WHERE 
            (ABS(A.ZLATITUDE - E.ZLATITUDE) > 0.0001 OR ABS(A.ZLONGITUDE - E.ZLONGITUDE) > 0.0001)
            AND A.ZLATITUDE IS NOT NULL 
            AND E.ZLATITUDE IS NOT NULL
            AND A.ZLATITUDE > -179.9
            AND E.ZLATITUDE > -179.9
        """

        cursor.execute(query)
        results = cursor.fetchall()
        
        data = []
        for row in results:
            data.append({
                "filename": row['ZFILENAME'],
                "current_lat": row['CurrentLat'],
                "current_lon": row['CurrentLon'],
                "original_lat": row['OriginalLat'],
                "original_lon": row['OriginalLon'],
                "date_modified": convert_timestamp(row['DateModified']),
                "original_date_created": convert_timestamp(row['OriginalDateCreated'])
            })
        
        conn.close()
        return data
    except Exception as e:
        log_callback(f"Error reading database: {str(e)}\n")
        return []

class IPhoneyApp:
    def __init__(self, root):
        self.root = root
        self.root.title("iPhoney Locations")
        self.root.geometry("700x500")
        
        # Header
        header_frame = tk.Frame(root, pady=10)
        header_frame.pack(fill="x")
        tk.Label(header_frame, text="iPhoney Locations", font=("Helvetica", 20, "bold")).pack()
        tk.Label(header_frame, text="Modified Locations in iOS Photos Mapper", font=("Helvetica", 10)).pack()

        # File Selection
        file_frame = tk.Frame(root, pady=10, padx=10)
        file_frame.pack(fill="x")
        
        tk.Label(file_frame, text="Select Photos.sqlite Database:").pack(anchor="w")
        
        self.file_entry = tk.Entry(file_frame, width=50)
        self.file_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        
        browse_btn = tk.Button(file_frame, text="Browse...", command=self.browse_file)
        browse_btn.pack(side="right")

        # Action Button
        btn_frame = tk.Frame(root, pady=10)
        btn_frame.pack()
        
        self.run_btn = tk.Button(btn_frame, text="Generate Map", command=self.generate_map, bg="#007AFF", fg="black", font=("Helvetica", 12, "bold"), padx=20, pady=5)
        self.run_btn.pack()

        # Log Area
        log_frame = tk.Frame(root, padx=10, pady=10)
        log_frame.pack(fill="both", expand=True)
        
        tk.Label(log_frame, text="Analysis Log:").pack(anchor="w")
        self.log_text = scrolledtext.ScrolledText(log_frame, height=10)
        self.log_text.pack(fill="both", expand=True)

    def log(self, message):
        self.log_text.insert(tk.END, message)
        self.log_text.see(tk.END)
        self.root.update_idletasks()

    def browse_file(self):
        filename = filedialog.askopenfilename(
            title="Select Photos Database",
            filetypes=[("SQLite Files", "*.sqlite *.sqlite3 *.db"), ("All Files", "*.*")]
        )
        if filename:
            self.file_entry.delete(0, tk.END)
            self.file_entry.insert(0, filename)

    def generate_map(self):
        db_path = self.file_entry.get()
        if not db_path:
            messagebox.showwarning("Input Error", "Please select a database file first.")
            return

        self.log_text.delete(1.0, tk.END)
        self.log(f"Starting analysis on: {db_path}\n")
        self.log("-" * 40 + "\n")

        shifts = get_location_shifts(db_path, self.log)

        if not shifts:
            self.log("No location shifts found in this database.\n")
            return

        self.log(f"Found {len(shifts)} shifted assets.\n")
        
        # Center map
        start_lat = shifts[0]['original_lat']
        start_lon = shifts[0]['original_lon']
        
        try:
            m = folium.Map(location=[start_lat, start_lon], zoom_start=3, tiles="CartoDB positron")

            for item in shifts:
                self.log(f"Mapping {item['filename']}...\n")
                
                # --- Original Location Marker ---
                orig_html = f"""
                <div style="font-family: sans-serif; width: 200px;">
                    <h4 style="margin-bottom: 5px; color: green;">Original Location</h4>
                    <b>File:</b> {item['filename']}<br>
                    <b>Created:</b> {item['original_date_created']}<br>
                    <b>Coords:</b> {item['original_lat']:.4f}, {item['original_lon']:.4f}
                </div>
                """
                folium.Marker(
                    location=[item['original_lat'], item['original_lon']],
                    popup=folium.Popup(orig_html, max_width=250),
                    tooltip=f"Original: {item['filename']}",
                    icon=folium.Icon(color="green", icon="camera", prefix='fa')
                ).add_to(m)
                
                # --- Altered Location Marker ---
                mod_html = f"""
                <div style="font-family: sans-serif; width: 200px;">
                    <h4 style="margin-bottom: 5px; color: red;">Modified Location</h4>
                    <b>File:</b> {item['filename']}<br>
                    <b>Modified:</b> {item['date_modified']}<br>
                    <b>Original Date:</b> {item['original_date_created']}<br>
                    <b>Coords:</b> {item['current_lat']:.4f}, {item['current_lon']:.4f}
                </div>
                """
                folium.Marker(
                    location=[item['current_lat'], item['current_lon']],
                    popup=folium.Popup(mod_html, max_width=250),
                    tooltip=f"Modified: {item['filename']}",
                    icon=folium.Icon(color="red", icon="edit", prefix='fa')
                ).add_to(m)
                
                # --- Arrow (Orange Line) ---
                folium.PolyLine(
                    locations=[[item['original_lat'], item['original_lon']], [item['current_lat'], item['current_lon']]],
                    color="orange",
                    weight=3,
                    opacity=0.8,
                    dash_array='10'
                ).add_to(m)

            # Save map
            output_dir = os.path.dirname(db_path)
            output_file = os.path.join(output_dir, "iPhoney_Locations_Map.html")
            m.save(output_file)
            
            self.log("-" * 40 + "\n")
            self.log(f"SUCCESS! Map saved to:\n{output_file}\n")
            
            # Ask to open
            if messagebox.askyesno("Success", "Map generated successfully!\n\nDo you want to open it now?"):
                webbrowser.open('file://' + output_file)

        except Exception as e:
            self.log(f"\nError generating map: {str(e)}\n")
            messagebox.showerror("Error", f"Failed to generate map:\n{str(e)}")

if __name__ == "__main__":
    root = tk.Tk()
    app = IPhoneyApp(root)
    root.mainloop()
