#!/home/adec/venvs/adec/bin/python
import tkinter as tk
from tkinter import ttk
import subprocess
from pathlib import Path

home_dir = Path('/home')/'adec'

# These arguments must match those in the adec.py script.
args = [('--raise_platform', 'Raise platform'),
        ('--lower_platform', 'Lower platform'),
        ('--go', 'Go for deployment'),
        ('--stop', 'Stop deployment'),
        ('--shutdown', 'Shutdown ADEC system')]

def do_action(action):
    subprocess.run(['adec', action], cwd=home_dir)

def create_app():
    """A simple GUI to control ADEC functions."""
    root = tk.Tk()
    root.title("ADEC controller")
    root.geometry("600x400")
    root.configure(background='gold1')

    style = ttk.Style()
    style.configure("TButton", foreground="blue", background="gray", justify=tk.CENTER,
                    borderwidth=2, font=('Helvetica', 24))

    for arg, label in args:
        ttk.Button(root, text=label, command=lambda a=arg: do_action(a), style='TButton')\
            .pack(side='top', fill='both', expand=True, pady=5, padx=10)

    # Start the Tkinter event loop
    root.mainloop()

if __name__ == "__main__":
    create_app()
