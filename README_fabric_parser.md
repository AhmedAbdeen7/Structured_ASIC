# Fabric Parser

A Python parser that combines `fabric_cells.yaml` and `pins.yaml` into a unified `fabric_db.json` database.

## Overview

The fabric parser creates a master database containing:
- **All physical cell instances** from `fabric_cells.yaml` (158,760 cells across 3,240 tiles)
- **All I/O pin locations** from `pins.yaml` (122 pins)
- **Metadata** including die dimensions, units, layers, tracks, etc.

## Usage

### Basic Usage

```bash
python fabric_parser.py
```

This will:
- Read `fabric/fabric_cells.yaml`
- Read `fabric/pins.yaml`
- Output `fabric_db.json`

### Custom Paths

```bash
python fabric_parser.py <fabric_cells.yaml> <pins.yaml> <output.json>
```

Example:
```bash
python fabric_parser.py fabric/fabric_cells.yaml fabric/pins.yaml my_fabric_db.json
```

## Output Format

The `fabric_db.json` contains:

```json
{
  "version": "1.0",
  "created_by": "fabric_parser.py",
  "metadata": {
    "fabric_cells": { ... },
    "pins": { ... }
  },
  "statistics": {
    "total_cells": 158760,
    "total_tiles": 3240,
    "total_pins": 122,
    "pins_by_side": { ... }
  },
  "fabric_cells": {
    "by_tile": { ... },      // Organized by tile name
    "flat_list": [ ... ]      // Flat list for easy lookup
  },
  "pins": {
    "all": [ ... ],           // All pins
    "by_side": { ... }        // Organized by side (north/south/east/west)
  }
}
```

### Cell Entry Structure

Each cell in `fabric_cells.flat_list` contains:
```json
{
  "name": "T0Y0__R0_TAP_0",
  "tile": "T0Y0",
  "tile_position": {"x": 0, "y": 0},
  "position": {"x": 5.0, "y": 5.0},
  "orientation": "N"
}
```

### Pin Entry Structure

Each pin in `pins.all` contains:
```json
{
  "name": "in_0",
  "side": "south",
  "layer": "met2",
  "position": {"x_um": 4.83, "y_um": 0.0},
  "direction": "INPUT",
  "status": "FIXED"
}
```

## Example Usage in Python

```python
import json

# Load the fabric database
with open('fabric_db.json', 'r') as f:
    fabric_db = json.load(f)

# Get statistics
print(f"Total cells: {fabric_db['statistics']['total_cells']}")
print(f"Total tiles: {fabric_db['statistics']['total_tiles']}")

# Find a specific tile
tile = fabric_db['fabric_cells']['by_tile']['T0Y0']
print(f"Tile T0Y0 has {tile['cell_count']} cells")

# Find all pins on the south side
south_pins = fabric_db['pins']['by_side']['south']
print(f"South side has {len(south_pins)} pins")

# Search for a specific cell
cell = next((c for c in fabric_db['fabric_cells']['flat_list'] 
             if c['name'] == 'T0Y0__R0_NAND_0'), None)
if cell:
    print(f"Cell found at position: {cell['position']}")
```

## Dependencies

- Python 3.6+
- PyYAML (`pip install pyyaml`)

## Statistics

Based on the current fabric:
- **Total Cells**: 158,760
- **Total Tiles**: 3,240 (36×90 grid)
- **Total Pins**: 122
  - North: 30
  - South: 32
  - East: 30
  - West: 30

