"""Read GPX metadata and coordinate points."""

from dataclasses import dataclass
from datetime import datetime, timezone
import math
import xml.etree.ElementTree as ET
from pathlib import Path


_POINT_TYPES = {"wpt": "Waypoint", "rtept": "Route", "trkpt": "Track"}


@dataclass(frozen=True)
class Coordinate:
    """A GPX point with its source fields and derived track information."""

    point_type: str
    latitude: str
    longitude: str
    context: str
    context_fields: tuple[tuple[str, str], ...]
    fields: tuple[tuple[str, str], ...]
    segment_distance_m: float | None = None
    speed_kmh: float | None = None


@dataclass(frozen=True)
class GpxDocument:
    """Document-level information and every supported GPX point."""

    version: str
    creator: str
    fields: tuple[tuple[str, str], ...]
    coordinates: tuple[Coordinate, ...]
    total_distance_m: float


class GpxFormatError(ValueError):
    """Raised when a GPX document has an invalid structure or coordinate."""


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _element_fields(
    element: ET.Element,
    prefix: str,
    excluded_children: set[str] | None = None,
) -> tuple[tuple[str, str], ...]:
    """Flatten an element's attributes and text into labeled values."""
    excluded_children = excluded_children or set()
    values: list[tuple[str, str]] = []

    def add_attributes(node: ET.Element, path: str) -> None:
        for name, value in node.attrib.items():
            local_name = _local_name(name)
            if path == "Point" and local_name in {"lat", "lon"}:
                continue
            values.append((f"{path}/@{local_name}", value))

    def visit(node: ET.Element, path: str) -> None:
        add_attributes(node, path)
        text = (node.text or "").strip()
        if text:
            values.append((path, text))
        for child in node:
            child_name = _local_name(child.tag)
            visit(child, f"{path}/{child_name}")

    add_attributes(element, prefix)
    for child in element:
        child_name = _local_name(child.tag)
        if child_name.lower() not in excluded_children:
            visit(child, f"{prefix}/{child_name}")
    return tuple(values)


def _parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    return timestamp


def _distance_m(latitude_a: float, longitude_a: float, latitude_b: float, longitude_b: float) -> float:
    """Return the great-circle distance between two points in meters."""
    earth_radius_m = 6_371_000
    lat_a = math.radians(latitude_a)
    lat_b = math.radians(latitude_b)
    delta_lat = lat_b - lat_a
    delta_lon = math.radians(longitude_b - longitude_a)
    haversine = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat_a) * math.cos(lat_b) * math.sin(delta_lon / 2) ** 2
    )
    return 2 * earth_radius_m * math.asin(math.sqrt(min(1.0, haversine)))


def load_gpx(path: str | Path) -> GpxDocument:
    """Load GPX 1.0 or 1.1 fields and all waypoint, route, and track points."""
    root = ET.parse(path).getroot()
    if _local_name(root.tag).lower() != "gpx":
        raise GpxFormatError("The selected file does not have a GPX document root.")

    version = root.get("version", "")
    creator = root.get("creator", "")
    document_fields = list(_element_fields(root, "Document", {"wpt", "rte", "trk"}))
    coordinates: list[Coordinate] = []
    total_distance = 0.0

    def append_segment(
        elements: list[ET.Element],
        point_type: str,
        context: str,
        context_fields: tuple[tuple[str, str], ...],
    ) -> None:
        nonlocal total_distance
        previous_location: tuple[float, float] | None = None
        previous_time: datetime | None = None
        segment_distance = 0.0

        for element in elements:
            latitude = element.get("lat")
            longitude = element.get("lon")
            if latitude is None or longitude is None:
                raise GpxFormatError(
                    f"A {point_type.lower()} point is missing latitude or longitude."
                )
            try:
                latitude_value = float(latitude)
                longitude_value = float(longitude)
            except ValueError as error:
                raise GpxFormatError(
                    f"A {point_type.lower()} point has a non-numeric coordinate."
                ) from error

            if (
                not math.isfinite(latitude_value)
                or not math.isfinite(longitude_value)
                or not -90 <= latitude_value <= 90
                or not -180 <= longitude_value <= 180
            ):
                raise GpxFormatError(
                    f"A {point_type.lower()} point has coordinates outside valid ranges."
                )

            fields = _element_fields(element, "Point")
            point_time_text = next(
                (value for name, value in fields if name.rsplit("/", 1)[-1].lower() == "time"),
                None,
            )
            point_time = _parse_timestamp(point_time_text)
            point_distance = None
            speed_kmh = None

            if point_type != "Waypoint":
                point_distance = segment_distance
                if previous_location is not None:
                    leg_distance = _distance_m(
                        previous_location[0],
                        previous_location[1],
                        latitude_value,
                        longitude_value,
                    )
                    segment_distance += leg_distance
                    total_distance += leg_distance
                    point_distance = segment_distance
                    if previous_time is not None and point_time is not None:
                        elapsed_seconds = (point_time - previous_time).total_seconds()
                        if elapsed_seconds > 0:
                            speed_kmh = leg_distance / elapsed_seconds * 3.6

            coordinates.append(
                Coordinate(
                    point_type=point_type,
                    latitude=latitude,
                    longitude=longitude,
                    context=context,
                    context_fields=context_fields,
                    fields=fields,
                    segment_distance_m=point_distance,
                    speed_kmh=speed_kmh,
                )
            )
            previous_location = (latitude_value, longitude_value)
            previous_time = point_time

    waypoints = [child for child in root if _local_name(child.tag).lower() == "wpt"]
    for index, waypoint in enumerate(waypoints, start=1):
        append_segment(
            [waypoint],
            "Waypoint",
            f"Waypoint {index}",
            (),
        )

    routes = [child for child in root if _local_name(child.tag).lower() == "rte"]
    for route_index, route in enumerate(routes, start=1):
        context_fields = _element_fields(route, f"Route {route_index}", {"rtept"})
        route_name = next(
            (value for name, value in context_fields if name.lower().endswith("/name")),
            None,
        )
        context = f"Route {route_index}" + (f": {route_name}" if route_name else "")
        route_points = [child for child in route if _local_name(child.tag).lower() == "rtept"]
        append_segment(route_points, "Route", context, context_fields)

    tracks = [child for child in root if _local_name(child.tag).lower() == "trk"]
    for track_index, track in enumerate(tracks, start=1):
        track_fields = _element_fields(track, f"Track {track_index}", {"trkseg"})
        track_name = next(
            (value for name, value in track_fields if name.lower().endswith("/name")),
            None,
        )
        track_context = f"Track {track_index}" + (f": {track_name}" if track_name else "")
        segments = [child for child in track if _local_name(child.tag).lower() == "trkseg"]
        for segment_index, segment in enumerate(segments, start=1):
            segment_fields = _element_fields(
                segment,
                f"Track {track_index}/Segment {segment_index}",
                {"trkpt"},
            )
            context_fields = track_fields + segment_fields
            context = f"{track_context} / Segment {segment_index}"
            track_points = [
                child for child in segment if _local_name(child.tag).lower() == "trkpt"
            ]
            append_segment(track_points, "Track", context, context_fields)

    return GpxDocument(
        version=version,
        creator=creator,
        fields=tuple(document_fields),
        coordinates=tuple(coordinates),
        total_distance_m=total_distance,
    )


def load_coordinates(path: str | Path) -> list[Coordinate]:
    """Compatibility helper returning the document's coordinate list."""
    return list(load_gpx(path).coordinates)
