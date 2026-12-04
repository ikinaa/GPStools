"""Open GPX coordinate data in web maps."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
from typing import Sequence
from urllib.parse import urlencode
import webbrowser

from gpstools.gpx import Coordinate


MAX_GOOGLE_MAP_POINTS = 11
OSM_TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"

_map_path = Path(tempfile.gettempdir()) / "GPStools" / "current-track.html"
_map_server: ThreadingHTTPServer | None = None


def google_maps_url(points: Sequence[Coordinate]) -> tuple[str, int]:
    """Build a Google Maps directions URL using no more than 11 GPX points."""
    if not points:
        raise ValueError("The GPX file contains no points to map.")

    if len(points) == 1:
        query = f"{points[0].latitude},{points[0].longitude}"
        return (
            "https://www.google.com/maps/search/?"
            + urlencode((("api", "1"), ("query", query))),
            1,
        )

    if len(points) <= MAX_GOOGLE_MAP_POINTS:
        selected = list(points)
    else:
        selected_indices = [
            round(index * (len(points) - 1) / (MAX_GOOGLE_MAP_POINTS - 1))
            for index in range(MAX_GOOGLE_MAP_POINTS)
        ]
        selected = [points[index] for index in selected_indices]

    parameters = [
        ("api", "1"),
        ("origin", f"{selected[0].latitude},{selected[0].longitude}"),
        ("destination", f"{selected[-1].latitude},{selected[-1].longitude}"),
        ("travelmode", "driving"),
    ]
    if len(selected) > 2:
        parameters.append(
            (
                "waypoints",
                "|".join(f"{point.latitude},{point.longitude}" for point in selected[1:-1]),
            )
        )
    return (
        "https://www.google.com/maps/dir/?" + urlencode(parameters),
        len(selected),
    )


def _point_groups(points: Sequence[Coordinate]) -> list[list[list[float | int]]]:
    """Group points into line segments without joining separate GPX segments."""
    groups: list[list[list[float | int]]] = []
    current_context: str | None = None
    current_group: list[list[float | int]] = []

    for index, point in enumerate(points, start=1):
        if point.point_type == "Waypoint":
            if current_group:
                groups.append(current_group)
                current_group = []
            groups.append([[float(point.latitude), float(point.longitude), index]])
            current_context = None
            continue

        if current_context is not None and point.context != current_context:
            groups.append(current_group)
            current_group = []
        current_context = point.context
        current_group.append([float(point.latitude), float(point.longitude), index])

    if current_group:
        groups.append(current_group)
    return groups


def _map_html(points: Sequence[Coordinate]) -> str:
    groups = json.dumps(_point_groups(points), separators=(",", ":"))
    tile_url = json.dumps(OSM_TILE_URL)
    point_count = sum(len(group) for group in _point_groups(points))
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>GPStools — GPX map</title>
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
  <style>
    html, body, #map {{ height: 100%; margin: 0; }}
    .map-title {{
      position: absolute; z-index: 1000; top: 10px; left: 50px;
      padding: 7px 10px; background: white; border-radius: 4px;
      box-shadow: 0 1px 5px #777; font: 14px sans-serif;
    }}
  </style>
</head>
<body>
  <div class="map-title">GPStools · {point_count} GPX points</div>
  <div id="map"></div>
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
  <script>
    const groups = {groups};
    const allPoints = groups.flat();
    const map = L.map("map");
    L.tileLayer({tile_url}, {{
      maxZoom: 19,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
    }}).addTo(map);
    L.control.scale().addTo(map);

    for (const group of groups) {{
      const line = group.map(point => [point[0], point[1]]);
      if (line.length > 1) {{
        L.polyline(line, {{color: "#1565c0", weight: 4, opacity: 0.85}}).addTo(map);
      }}
      for (const point of group) {{
        const marker = L.circleMarker([point[0], point[1]], {{
          radius: 4, color: "#0d47a1", weight: 1, fillColor: "#42a5f5", fillOpacity: 0.9
        }}).addTo(map);
        marker.bindPopup(
          "Point " + point[2] + "<br>" + point[0].toFixed(7) + ", " + point[1].toFixed(7)
        );
      }}
    }}

    if (allPoints.length === 1) {{
      map.setView([allPoints[0][0], allPoints[0][1]], 16);
    }} else if (allPoints.length > 1) {{
      map.fitBounds(L.latLngBounds(allPoints.map(point => [point[0], point[1]])), {{
        padding: [28, 28], maxZoom: 16
      }});
    }} else {{
      map.setView([0, 0], 2);
    }}
  </script>
</body>
</html>
"""


class _LocalMapHandler(BaseHTTPRequestHandler):
    """Serve only the generated GPStools map page over localhost."""

    def do_GET(self) -> None:
        if self.path.split("?", 1)[0] != "/current-track.html":
            self.send_error(404)
            return
        try:
            content = _map_path.read_bytes()
        except OSError:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, _format: str, *args: object) -> None:
        return


def open_google_maps(points: Sequence[Coordinate]) -> tuple[int, int]:
    """Open Google Maps, returning (used point count, total point count)."""
    url, selected_count = google_maps_url(points)
    if not webbrowser.open_new_tab(url):
        raise RuntimeError("Could not open the default web browser.")
    return selected_count, len(points)


def open_openstreetmap(points: Sequence[Coordinate]) -> None:
    """Open a local interactive map showing every GPX point on OSM tiles."""
    global _map_server
    if not points:
        raise ValueError("The GPX file contains no points to map.")

    _map_path.parent.mkdir(parents=True, exist_ok=True)
    _map_path.write_text(_map_html(points), encoding="utf-8")

    if _map_server is None:
        _map_server = ThreadingHTTPServer(("127.0.0.1", 0), _LocalMapHandler)
        thread = threading.Thread(target=_map_server.serve_forever, daemon=True)
        thread.start()

    port = _map_server.server_address[1]
    url = f"http://127.0.0.1:{port}/current-track.html"
    if not webbrowser.open_new_tab(url):
        raise RuntimeError("Could not open the default web browser.")
