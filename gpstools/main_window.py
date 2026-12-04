"""Main application window."""

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from xml.etree.ElementTree import ParseError

from gpstools.gpx import Coordinate, GpxDocument, GpxFormatError, load_gpx
from gpstools.maps import open_google_maps, open_openstreetmap


class MainWindow:
    """The GPStools window for opening GPX files and exploring their contents."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("GPStools")
        self.root.geometry("1050x700")
        self.root.minsize(600, 400)
        self.document: GpxDocument | None = None
        self.coordinates_by_row: dict[str, Coordinate] = {}
        self.current_path: Path | None = None

        self.main_frame = ttk.Frame(self.root, padding=12)
        self.main_frame.pack(fill=tk.BOTH, expand=True)

        toolbar = ttk.Frame(self.main_frame)
        toolbar.pack(fill=tk.X, pady=(0, 8))

        self.open_button = ttk.Button(toolbar, text="Open GPX…", command=self.open_gpx)
        self.open_button.pack(side=tk.LEFT)

        self.google_button = ttk.Button(
            toolbar, text="Google Maps", command=self.map_in_google, state=tk.DISABLED
        )
        self.google_button.pack(side=tk.LEFT, padx=(8, 0))

        self.osm_button = ttk.Button(
            toolbar, text="OpenStreetMap", command=self.map_in_openstreetmap, state=tk.DISABLED
        )
        self.osm_button.pack(side=tk.LEFT, padx=(8, 0))

        self.status = tk.StringVar(value="Open a GPX file to view its contents.")
        ttk.Label(toolbar, textvariable=self.status).pack(
            side=tk.LEFT, padx=(12, 0), fill=tk.X, expand=True
        )

        list_frame = ttk.Frame(self.main_frame)
        list_frame.pack(fill=tk.BOTH, expand=True)

        columns = (
            "number",
            "type",
            "segment",
            "latitude",
            "longitude",
            "elevation",
            "time",
            "distance",
            "speed",
        )
        self.coordinate_list = ttk.Treeview(
            list_frame,
            columns=columns,
            show="headings",
            selectmode="browse",
        )
        headings = {
            "number": "#",
            "type": "Type",
            "segment": "Track / segment",
            "latitude": "Latitude",
            "longitude": "Longitude",
            "elevation": "Elevation",
            "time": "Time",
            "distance": "Segment distance (m)",
            "speed": "Speed (km/h)",
        }
        widths = {
            "number": 55,
            "type": 90,
            "segment": 190,
            "latitude": 150,
            "longitude": 150,
            "elevation": 100,
            "time": 190,
            "distance": 145,
            "speed": 120,
        }
        numeric_columns = {"number", "latitude", "longitude", "elevation", "distance", "speed"}
        for column in columns:
            self.coordinate_list.heading(column, text=headings[column])
            self.coordinate_list.column(
                column,
                width=widths[column],
                anchor=tk.E if column in numeric_columns else tk.W,
                stretch=column == "segment",
            )

        vertical_scrollbar = ttk.Scrollbar(
            list_frame, orient=tk.VERTICAL, command=self.coordinate_list.yview
        )
        horizontal_scrollbar = ttk.Scrollbar(
            list_frame, orient=tk.HORIZONTAL, command=self.coordinate_list.xview
        )
        self.coordinate_list.configure(
            yscrollcommand=vertical_scrollbar.set,
            xscrollcommand=horizontal_scrollbar.set,
        )
        self.coordinate_list.grid(row=0, column=0, sticky="nsew")
        vertical_scrollbar.grid(row=0, column=1, sticky="ns")
        horizontal_scrollbar.grid(row=1, column=0, sticky="ew")
        list_frame.rowconfigure(0, weight=1)
        list_frame.columnconfigure(0, weight=1)
        self.coordinate_list.bind("<<TreeviewSelect>>", self.show_selected_point)

        details_frame = ttk.LabelFrame(self.main_frame, text="File and point details", padding=6)
        details_frame.pack(fill=tk.X, pady=(8, 0))
        self.details = tk.Text(details_frame, height=7, wrap=tk.WORD, state=tk.DISABLED)
        details_scrollbar = ttk.Scrollbar(
            details_frame, orient=tk.VERTICAL, command=self.details.yview
        )
        self.details.configure(yscrollcommand=details_scrollbar.set)
        self.details.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        details_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    def open_gpx(self) -> None:
        """Choose a GPX file and display its points and available metadata."""
        path = filedialog.askopenfilename(
            parent=self.root,
            title="Open GPX file",
            filetypes=(("GPX files", "*.gpx"), ("All files", "*.*")),
        )
        if not path:
            return

        try:
            document = load_gpx(path)
        except (OSError, ParseError, GpxFormatError) as error:
            messagebox.showerror("Could not open GPX file", str(error), parent=self.root)
            return

        self.document = document
        self.current_path = Path(path)
        map_state = tk.NORMAL if document.coordinates else tk.DISABLED
        self.google_button.configure(state=map_state)
        self.osm_button.configure(state=map_state)
        self.coordinates_by_row.clear()
        self.coordinate_list.delete(*self.coordinate_list.get_children())

        for number, coordinate in enumerate(document.coordinates, start=1):
            row_id = f"point-{number}"
            self.coordinates_by_row[row_id] = coordinate
            values = (
                number,
                coordinate.point_type,
                coordinate.context,
                coordinate.latitude,
                coordinate.longitude,
                self._field_value(coordinate.fields, "ele"),
                self._field_value(coordinate.fields, "time"),
                self._format_number(coordinate.segment_distance_m),
                self._format_number(coordinate.speed_kmh),
            )
            self.coordinate_list.insert("", tk.END, iid=row_id, values=values)

        point_count = len(document.coordinates)
        distance_km = document.total_distance_m / 1000
        version_text = f"GPX {document.version}" if document.version else "GPX"
        creator_text = f" · {document.creator}" if document.creator else ""
        self.status.set(
            f"{self.current_path.name} · {version_text}{creator_text} · "
            f"{point_count} points · {distance_km:.2f} km"
        )
        self._show_file_details()
        children = self.coordinate_list.get_children()
        if children:
            self.coordinate_list.selection_set(children[0])
            self.coordinate_list.focus(children[0])
            self.show_selected_point()

    def map_in_google(self) -> None:
        """Open a directions view through representative GPX points."""
        if self.document is None:
            return
        try:
            used_count, total_count = open_google_maps(self.document.coordinates)
        except (ValueError, RuntimeError) as error:
            messagebox.showerror("Could not open Google Maps", str(error), parent=self.root)
            return

        explanation = (
            "Google Maps calculates a road route through the selected points; it does not draw "
            "the original GPX line exactly. Use OpenStreetMap for the exact recorded track."
        )
        if used_count < total_count:
            explanation += (
                f" Google Maps allows up to 9 intermediate stops, so this link uses "
                f"{used_count} representative points out of {total_count}."
            )
        messagebox.showinfo("Google Maps", explanation, parent=self.root)

    def map_in_openstreetmap(self) -> None:
        """Open a map showing every GPX point over OpenStreetMap tiles."""
        if self.document is None:
            return
        try:
            open_openstreetmap(self.document.coordinates)
        except (OSError, RuntimeError, ValueError) as error:
            messagebox.showerror(
                "Could not open OpenStreetMap", str(error), parent=self.root
            )

    @staticmethod
    def _field_value(fields: tuple[tuple[str, str], ...], suffix: str) -> str:
        value = next(
            (value for name, value in fields if name.rsplit("/", 1)[-1].lower() == suffix),
            "",
        )
        return value

    @staticmethod
    def _format_number(value: float | None) -> str:
        return "" if value is None else f"{value:.1f}"

    def _write_details(self, lines: list[str]) -> None:
        self.details.configure(state=tk.NORMAL)
        self.details.delete("1.0", tk.END)
        self.details.insert("1.0", "\n".join(lines))
        self.details.configure(state=tk.DISABLED)

    def _show_file_details(self) -> None:
        if self.document is None or self.current_path is None:
            return
        lines = [
            f"File: {self.current_path}",
            f"GPX version: {self.document.version or 'unspecified'}",
            f"Creator: {self.document.creator or 'unspecified'}",
            f"Points: {len(self.document.coordinates)}",
            f"Total route and track distance: {self.document.total_distance_m / 1000:.3f} km",
        ]
        for name, value in self.document.fields:
            lines.append(f"{name}: {value}")
        self._write_details(lines)

    def show_selected_point(self, _event: tk.Event | None = None) -> None:
        """Show all retained data for the selected point."""
        if self.document is None:
            return
        selected = self.coordinate_list.selection()
        if not selected:
            self._show_file_details()
            return

        coordinate = self.coordinates_by_row.get(selected[0])
        if coordinate is None:
            return

        row_number = self.coordinate_list.index(selected[0]) + 1
        lines = [
            f"File: {self.current_path}",
            f"Point: {row_number} of {len(self.document.coordinates)} · {coordinate.point_type}",
            f"Context: {coordinate.context}",
            f"Latitude: {coordinate.latitude}",
            f"Longitude: {coordinate.longitude}",
        ]
        if coordinate.segment_distance_m is not None:
            lines.append(f"Distance from segment start: {coordinate.segment_distance_m:.1f} m")
        if coordinate.speed_kmh is not None:
            lines.append(f"Speed since previous point: {coordinate.speed_kmh:.2f} km/h")

        for name, value in coordinate.context_fields:
            lines.append(f"{name}: {value}")
        for name, value in coordinate.fields:
            lines.append(f"{name}: {value}")
        self._write_details(lines)


def run() -> None:
    """Create and run the application window."""
    root = tk.Tk()
    MainWindow(root)
    root.mainloop()
