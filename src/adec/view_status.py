import tkinter as tk
import sqlite3
from tkinter import ttk
import datetime as dt

query_interval = 5000  # [ms]

queries = ["SELECT 'Battery current', format('%.2f A', current) FROM environment",
           "SELECT 'Battery voltage', format('%.1f V', voltage) FROM environment",
           "SELECT 'Internal temperature', format('%.1f °C', temperature) FROM environment",
           "SELECT 'Internal humidity', format('%.1f %%', humidity) FROM environment",
           "SELECT 'Internal pressure', format('%.1f hPa', pressure) FROM environment",
           "SELECT 'External temperature', format('%.1f °C', temperature) FROM ct",
           "SELECT 'Salinity', format('%.1f PSU', salinity) FROM ct",]

def display_data():
    # Connect to the database
    conn = sqlite3.connect('/home/adec/logs/adec.db')
    cursor = conn.cursor()

    # Clear previous data
    for item in tree.get_children():
        tree.delete(item)

    # Insert data into the treeview
    t = dt.datetime.now().astimezone().strftime('%Y-%m-%d %H:%M:%S %Z')

    tree.insert('', 'end', values=['Timestamp', t])

    for q in queries:
        # Execute a query to fetch data (replace with your actual query)
        sql = q + " where (julianday(datetime)*86400) >= (julianday(datetime('now'))*86400-60)"\
                + " order by datetime desc limit 1;"
        cursor.execute(sql)
        rows = cursor.fetchall()
    
        for row in rows:
            tree.insert("", "end", values=row)

    # Close the connection
    conn.close()

    root.after(query_interval, display_data)

# Create the main window
root = tk.Tk()
root.title("ADEC Data Viewer")

# Create a Treeview widget to display data
tree = ttk.Treeview(root, columns=("#1", "#2"), show="headings")

# Define column headings (replace with your actual column names)
tree.heading("#1", text="Measurement")
tree.heading("#2", text="Value")
tree.pack(pady=10)

# Create a button to fetch and display data
# display_button = tk.Button(root, text="Display Data", command=display_data)
# display_button.pack()
close_button = tk.Button(root, text="Close", command=root.destroy)
close_button.pack()

root.after(1000, display_data)

root.mainloop()
