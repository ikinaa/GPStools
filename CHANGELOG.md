# Changelog

## [0.4.0] - 2026-12-04

### Added
- Add Google Maps and OpenStreetMap actions for opened GPX files.
- Show every GPX point on an OpenStreetMap-backed map, preserving separate track segments.
- Open a Google Maps route using up to 11 representative points.

### Changed
- None.

### Fixed
- None.

### Removed
- None.

### Technical
- OpenStreetMap map pages are served locally and use the browser to fetch map tiles.

## [0.3.0] - 2026-12-04

### Added
- Display GPX file and track metadata, timestamps, elevation, segment distance, and speed when available.
- Show all retained point fields, document fields, and extension values in a details pane.
- Support GPX 1.0 and 1.1 document layouts.

### Changed
- Expanded the coordinate table with track and segment context and additional point data.

### Fixed
- None.

### Removed
- None.

### Technical
- Calculate cumulative segment distance and speed from consecutive coordinates and timestamps.

## [0.2.1] - 2026-12-04

### Added
- None.

### Changed
- None.

### Fixed
- Fixed the main window layout by placing the coordinate list and its scrollbars in a dedicated frame.

### Removed
- None.

### Technical
- None.

## [0.2.0] - 2026-12-04

### Added
- Open GPX files and display waypoint, route, and track coordinates in a scrollable list.
- Validate GPX document roots and coordinate ranges before displaying points.

### Changed
- None.

### Fixed
- None.

### Removed
- None.

### Technical
- Added a dedicated GPX parsing module using Python's standard library.

## [0.1.0] - 2026-12-04

### Added
- Initial Tkinter desktop application with an empty GPStools main window.

### Changed
- None.

### Fixed
- None.

### Removed
- None.

### Technical
- Organized the entry point and main window into separate Python files.
