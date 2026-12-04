"""Main application window."""

import tkinter as tk
from tkinter import ttk


class MainWindow:
    """The empty GPStools application window."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("GPStools")
        self.root.geometry("800x600")
        self.root.minsize(480, 320)

        self.main_frame = ttk.Frame(self.root, padding=12)
        self.main_frame.pack(fill=tk.BOTH, expand=True)


def run() -> None:
    """Create and run the application window."""
    root = tk.Tk()
    MainWindow(root)
    root.mainloop()
