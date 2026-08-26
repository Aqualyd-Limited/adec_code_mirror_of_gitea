#!/home/adec/venvs/adec/bin/python
"""
A simple GUI to display ADEC status that runs on the internal ADEC
computer. Most data shown comes from the sqlite database.
"""
import datetime as dt
import sqlite3
import tkinter as tk
from tkinter import ttk

import cfg
import lib8relind
import SM16relind

query_interval = 5000  # [ms]

# The query output should be pairs of name and value
queries = ["SELECT 'Battery current', format('%.2f A', current),"\
                  "'Battery voltage', format('%.1f V', voltage),"\
                  "'Internal temperature', format('%.1f °C', temperature),"\
                  "'Internal humidity', format('%.1f %%', humidity),"\
                  "'Internal pressure', format('%.1f hPa', pressure) FROM environment",
           "SELECT 'External temperature', format('%.1f °C', temperature),"\
                  "'Salinity', format('%.1f PSU', salinity) FROM ct",
           "SELECT 'Approx. depth', format('%.1f m', (pressure+950-1020)*100/(9.81*1025)) "\
                    "FROM ping_metadata",
           "SELECT 'Activity', activity FROM status",]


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
        sql = q + " WHERE (julianday(datetime)*86400) >= (julianday(datetime('now'))*86400-60)"\
                + " ORDER BY datetime DESC LIMIT 1;"
        cursor.execute(sql)
        rows = cursor.fetchall()  # returns a list of tuples

        for row in rows:
            # we assume the row tuple is ordered [name1, value1, name2, value2, ...]
            # and split on that for the inserts into the treeview
            pairs = zip(row[0::2], row[1::2])
            for p in pairs:
                tree.insert("", "end", values=p)

    # Close the connection
    conn.close()

    # show which relays are on
    for i in range(1, 9):
        if lib8relind.get(cfg.mechanical_relays_stack, i):
            name = [k for k, v in cfg.relays.items()
                    if v == cfg.rs(cfg.mechanical_relays_stack, i)]
            tree.insert("", "end", values=(name[0]+' power', 'on'))

    relay = SM16relind.SM16relind(cfg.solid_state_relays_stack)
    for i in range(1, 17):
        if relay.get(i):
            name = [k for k, v in cfg.relays.items()
                    if v == cfg.rs(cfg.solid_state_relays_stack, i)]
            tree.insert("", "end", values=(name[0]+' power', 'on'))

    root.after(query_interval, display_data)


# Create the main window
root = tk.Tk()
root.title("ADEC Data Viewer")

close_button = tk.Button(root, text="Close", command=root.destroy)
close_button.pack(side='bottom', fill='both')

# Create a Treeview widget to display data
tree = ttk.Treeview(root, columns=("#1", "#2"), show="headings", height=15)
tree.heading("#1", text="Measurement")
tree.heading("#2", text="Value")
tree.pack(side='left', pady=10, fill='both', expand=True)

vsb = ttk.Scrollbar(orient='vertical', command=tree.yview)
vsb.pack(side='right', fill='y')

tree.configure(yscrollcommand=vsb.set)

root.after(1000, display_data)

root.mainloop()
