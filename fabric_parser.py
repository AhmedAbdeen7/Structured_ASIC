#!/usr/bin/env python3
"""
Fabric Parser - Creates master fabric_db from fabric.yaml, fabric_cells.yaml, pins.yaml and fabric.lib

This parser combines:
1. Fabric metadata from fabric.yaml (technology, site dimensions, cell definitions, tile template)
2. All physical cell instances from fabric_cells.yaml (with cell dimensions: width, height)
3. All I/O pin locations from pins.yaml
4. Pin capacitances from fabric.lib for each cell type

Output: JSON format fabric_db with:
- Tiles organized by position
- Cells with their types, dimensions (width_um, height_um, width_sites), and positions
- Pin capacitances for each cell type and individual cell instances
- I/O pins organized by side and in flat list
"""

import yaml
import json
import sys
import re
import pandas as pd
from pathlib import Path
from typing import Dict, List, Any, Optional


def load_yaml(file_path: Path) -> Dict[str, Any]:
    """Load and parse a YAML file."""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f)
    except FileNotFoundError:
        print(f"Error: File not found: {file_path}", file=sys.stderr)
        sys.exit(1)
    except yaml.YAMLError as e:
        print(f"Error parsing YAML file {file_path}: {e}", file=sys.stderr)
        sys.exit(1)


def build_template_to_celltype_map(tile_definition: Dict[str, Any]) -> Dict[str, str]:
    """Build a mapping from template_name to cell_type from tile_definition."""
    template_map = {}
    cells = tile_definition.get('cells', [])
    for cell_template in cells:
        template_name = cell_template.get('template_name', '')
        cell_type = cell_template.get('cell_type', '')
        if template_name and cell_type:
            template_map[template_name] = cell_type
    return template_map


def get_cell_info(template_name: str, template_map: Dict[str, str], 
                  cell_definitions: Dict[str, Any],
                  tile_definition: Dict[str, Any],
                  site_width_um: float, site_height_um: float) -> Dict[str, Any]:
    """
    Extract cell type, dimensions, and origin information from template name and metadata.
    
    Returns dict with 'cell_type', 'width_um', 'height_um', 'width_sites', 'origin_x', 'origin_y'.
    """
    # Get cell_type from template mapping
    cell_type = template_map.get(template_name, '')
    origin_x = None
    origin_y = None
    
    # Find origin_sites from tile_definition
    cells = tile_definition.get('cells', [])
    for cell_template in cells:
        if cell_template.get('template_name') == template_name:
            origin_sites = cell_template.get('origin_sites', {})
            origin_x = origin_sites.get('x', 0)
            origin_y = origin_sites.get('y', 0)
            if not cell_type:
                cell_type = cell_template.get('cell_type', '')
            break
    
    if not cell_type:
        # Fallback: try to infer from name pattern
        if 'NAND' in template_name:
            cell_type = 'sky130_fd_sc_hd__nand2_2'
        elif 'OR' in template_name:
            cell_type = 'sky130_fd_sc_hd__or2_2'
        elif 'INV' in template_name:
            cell_type = 'sky130_fd_sc_hd__clkinv_2'
        elif 'BUF' in template_name:
            cell_type = 'sky130_fd_sc_hd__clkbuf_4'
        elif 'TAP' in template_name:
            cell_type = 'sky130_fd_sc_hd__tapvpwrvgnd_1'
        elif 'DECAP' in template_name:
            if 'DECAP_3' in template_name or 'R2_DECAP_0' in template_name or 'R3_DECAP_0' in template_name:
                cell_type = 'sky130_fd_sc_hd__decap_3'
            else:
                cell_type = 'sky130_fd_sc_hd__decap_4'
        elif 'CONB' in template_name:
            cell_type = 'sky130_fd_sc_hd__conb_1'
        elif 'DFBBP' in template_name:
            cell_type = 'sky130_fd_sc_hd__dfbbp_1'
        elif 'FILL' in template_name:
            cell_type = 'sky130_fd_sc_hd__fill_1'
        else:
            return {
                'cell_type': '',
                'width_um': site_width_um,
                'height_um': site_height_um,
                'width_sites': 1,
                'origin_x': origin_x if origin_x is not None else 0,
                'origin_y': origin_y if origin_y is not None else 0
            }
    
    # Get width_sites from cell_definitions
    cell_def = cell_definitions.get(cell_type, {})
    width_sites = cell_def.get('width_sites', 1)
    
    # Calculate physical dimensions
    width_um = width_sites * site_width_um
    height_um = site_height_um  # Standard single-height cells
    
    return {
        'cell_type': cell_type,
        'width_um': width_um,
        'height_um': height_um,
        'width_sites': width_sites,
        'origin_x': origin_x if origin_x is not None else 0,
        'origin_y': origin_y if origin_y is not None else 0
    }


def parse_fabric_cells(fabric_cells_data: Dict[str, Any], 
                       fabric_metadata: Dict[str, Any]) -> Dict[str, Any]:
    """
    Parse fabric_cells.yaml to extract all cell instances.
    
    Returns a dictionary with:
    - metadata: version, units, position_semantics
    - cells_by_tile: organized by tile
    - cells_flat: flat list of all cells for easy lookup
    """
    # Handle the nested structure: fabric_cells_by_tile wraps everything
    if 'fabric_cells_by_tile' in fabric_cells_data:
        data = fabric_cells_data['fabric_cells_by_tile']
    else:
        data = fabric_cells_data
    
    # Get site dimensions and cell definitions from fabric metadata
    fabric_info = fabric_metadata.get('fabric_info', {})
    site_dims = fabric_info.get('site_dimensions_um', {})
    site_width_um = site_dims.get('width', 0.46)
    site_height_um = site_dims.get('height', 2.72)
    
    cell_definitions = fabric_metadata.get('cell_definitions', {})
    tile_definition = fabric_metadata.get('tile_definition', {})
    
    # Build template to cell_type mapping
    template_map = build_template_to_celltype_map(tile_definition)
    
    fabric_cells = {
        'metadata': {
            'version': data.get('version', 'unknown'),
            'units': data.get('units', {}),
            'position_semantics': data.get('position_semantics', '')
        },
        'cells_by_tile': {},
        'cells_flat': [],
        'tile_count': 0
    }
    
    tiles = data.get('tiles', {})
    fabric_cells['tile_count'] = len(tiles)
    
    for tile_name, tile_data in tiles.items():
        tile_x = tile_data.get('x', 0)
        tile_y = tile_data.get('y', 0)
        cells = tile_data.get('cells', [])
        
        # Store cells organized by tile
        fabric_cells['cells_by_tile'][tile_name] = {
            'tile_position': {'x': tile_x, 'y': tile_y},
            'cells': cells,
            'cell_count': len(cells)
        }
        
        # Also store in flat list for easy lookup
        for cell in cells:
            cell_name = cell.get('name', '')
            # Extract template name for lookup
            if '__' in cell_name:
                template_name = cell_name.split('__', 1)[1]
            else:
                template_name = cell_name
            
            cell_info = get_cell_info(template_name, template_map, 
                                     cell_definitions, tile_definition,
                                     site_width_um, site_height_um)
            
            cell_entry = {
                'tile_name': tile_name,
                'tile_x': float(tile_x),
                'tile_y': float(tile_y),
                'cell_name': template_name,
                'cell_type': cell_info['cell_type'],
                'origin_x': cell_info['origin_x'],
                'origin_y': cell_info['origin_y'],
                'width_sites': cell_info['width_sites'],
                'width_um': cell_info['width_um'],
                'height_um': cell_info['height_um'],
                'orientation': cell.get('orient', 'N'),
                'position': {'x': cell.get('x', 0), 'y': cell.get('y', 0)}
            }
            fabric_cells['cells_flat'].append(cell_entry)
    
    return fabric_cells


def parse_fabric_metadata(fabric_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Parse fabric.yaml to extract fabric metadata and definitions.
    
    Returns a dictionary with:
    - fabric_info: technology, site dimensions, units
    - fabric_layout: tiles_x, tiles_y
    - cell_definitions: cell types and their widths
    - tile_definition: tile template structure
    """
    fabric_metadata = {
        'fabric_info': fabric_data.get('fabric_info', {}),
        'fabric_layout': fabric_data.get('fabric_layout', {}),
        'cell_definitions': fabric_data.get('cell_definitions', {}),
        'tile_definition': fabric_data.get('tile_definition', {})
    }
    
    return fabric_metadata


def parse_lib_file(lib_path: Path) -> Dict[str, Dict[str, Any]]:
    """
    Parse LIB file to extract pin capacitances for each cell type.
    
    Returns a dictionary mapping cell_type -> {pin_name: {capacitance, direction}}
    """
    pin_capacitances = {}
    
    try:
        with open(lib_path, 'r', encoding='utf-8') as f:
            content = f.read()
    except FileNotFoundError:
        print(f"Warning: LIB file not found: {lib_path}", file=sys.stderr)
        return pin_capacitances
    
    # Pattern to match cell definitions
    cell_pattern = r'cell\s*\(["\']?([^"\']+)["\']?\)\s*\{'
    
    # Find all cell definitions
    cell_matches = list(re.finditer(cell_pattern, content, re.IGNORECASE))
    
    for i, cell_match in enumerate(cell_matches):
        cell_name = cell_match.group(1).strip()
        start_pos = cell_match.end()
        
        # Find the end of this cell block
        if i + 1 < len(cell_matches):
            end_pos = cell_matches[i + 1].start()
        else:
            end_pos = content.rfind('}', start_pos)
        
        cell_content = content[start_pos:end_pos]
        
        # Extract pin capacitances from this cell
        cell_pins = {}
        
        # Pattern to match pin definitions
        pin_pattern = r'pin\s*\(["\']?([^"\']+)["\']?\)\s*\{([^}]+)\}'
        
        pin_matches = re.finditer(pin_pattern, cell_content, re.IGNORECASE | re.DOTALL)
        
        for pin_match in pin_matches:
            pin_name = pin_match.group(1).strip()
            pin_content = pin_match.group(2)
            
            # Extract capacitance value
            cap_match = re.search(r'capacitance\s*:\s*([0-9.]+)', pin_content, re.IGNORECASE)
            capacitance = float(cap_match.group(1)) if cap_match else None
            
            # Extract direction
            dir_match = re.search(r'direction\s*:\s*["\']?([^"\';]+)["\']?', pin_content, re.IGNORECASE)
            direction = dir_match.group(1).strip().lower() if dir_match else None
            
            cell_pins[pin_name] = {
                'capacitance': capacitance,
                'direction': direction
            }
        
        if cell_pins:
            pin_capacitances[cell_name] = cell_pins
    
    return pin_capacitances


def parse_pins(pins_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Parse pins.yaml to extract all I/O pin locations.
    
    Returns a dictionary with:
    - metadata: version, units, layers, tracks, die info
    - pins: list of all pins with their properties
    - pins_by_side: pins organized by side (north, south, east, west)
    """
    pin_placement = pins_data.get('pin_placement', {})
    
    pins_info = {
        'metadata': {
            'version': pin_placement.get('version', 'unknown'),
            'units': pin_placement.get('units', {}),
            'layers': pin_placement.get('layers', {}),
            'tracks': pin_placement.get('tracks', {}),
            'die': pin_placement.get('die', {}),
            'core': pin_placement.get('core', {}),
            'groups_per_side': pin_placement.get('groups_per_side', 0),
            'pin_spacing_tracks': pin_placement.get('pin_spacing_tracks', 0),
            'pin_spacing_um': pin_placement.get('pin_spacing_um', {})
        },
        'pins': [],
        'pins_by_side': {
            'north': [],
            'south': [],
            'east': [],
            'west': []
        },
        'pin_count': 0
    }
    
    pins = pin_placement.get('pins', [])
    pins_info['pin_count'] = len(pins)
    
    for pin in pins:
        pin_entry = {
            'name': pin.get('name', ''),
            'side': pin.get('side', ''),
            'layer': pin.get('layer', ''),
            'position': {
                'x_um': pin.get('x_um', 0),
                'y_um': pin.get('y_um', 0)
            },
            'direction': pin.get('direction', ''),
            'status': pin.get('status', '')
        }
        
        pins_info['pins'].append(pin_entry)
        
        # Organize by side
        side = pin_entry['side'].lower()
        if side in pins_info['pins_by_side']:
            pins_info['pins_by_side'][side].append(pin_entry)
    
    return pins_info


def create_fabric_db(fabric_metadata: Dict[str, Any],
                     fabric_cells_info: Dict[str, Any], 
                     pins_info: Dict[str, Any],
                     pin_capacitances: Optional[Dict[str, Dict[str, Any]]] = None) -> Dict[str, Any]:
    """
    Combine fabric metadata, cells and pins into a unified fabric_db.
    
    Returns a comprehensive database structure with fabric data and metadata.
    """
    fabric_db = {
        'pins': {
            'all': pins_info['pins'],
            'by_side': pins_info['pins_by_side']
        },
        'metadata': {
            'fabric': fabric_metadata,
            'fabric_cells': {
                'version': fabric_cells_info.get('metadata', {}).get('version', 'unknown'),
                'units': fabric_cells_info.get('metadata', {}).get('units', {}),
                'position_semantics': fabric_cells_info.get('metadata', {}).get('position_semantics', '')
            },
            'pins': {
                'version': pins_info.get('metadata', {}).get('version', 'unknown'),
                'units': pins_info.get('metadata', {}).get('units', {}),
                'layers': pins_info.get('metadata', {}).get('layers', {}),
                'die': pins_info.get('metadata', {}).get('die', {}),
                'core': pins_info.get('metadata', {}).get('core', {})
            }
        },
        'fabric_cells': {
            'by_tile': fabric_cells_info['cells_by_tile'],
            'flat_list': fabric_cells_info['cells_flat']
        }
    }
    
    # Add pin capacitances if provided
    if pin_capacitances:
        fabric_db['cell_pin_capacitances'] = pin_capacitances
        # Also add pin capacitances to each cell in the flat list
        for cell_entry in fabric_db['fabric_cells']['flat_list']:
            cell_type = cell_entry.get('cell_type', '')
            if cell_type in pin_capacitances:
                cell_entry['pin_capacitances'] = pin_capacitances[cell_type]
        
        # Add to cells in by_tile structure
        for tile_name, tile_data in fabric_db['fabric_cells']['by_tile'].items():
            for cell in tile_data.get('cells', []):
                cell_name = cell.get('name', '')
                # Extract template name to get cell type
                if '__' in cell_name:
                    template_name = cell_name.split('__', 1)[1]
                else:
                    template_name = cell_name
                
                # Find cell type from fabric_metadata
                tile_def = fabric_metadata.get('tile_definition', {})
                template_map = build_template_to_celltype_map(tile_def)
                cell_type = template_map.get(template_name, '')
                
                if cell_type in pin_capacitances:
                    cell['pin_capacitances'] = pin_capacitances[cell_type]
    
    return fabric_db


def create_dataframes(fabric_db: Dict[str, Any]) -> Dict[str, pd.DataFrame]:
    """
    Create pandas DataFrames from fabric_db.
    
    Returns a dictionary with:
    - 'pins': DataFrame of all pins
    - 'cells': DataFrame of all cells (flat_list)
    - 'tiles': DataFrame summary of tiles
    - 'pin_capacitances': DataFrame of cell pin capacitances (if available)
    """
    dataframes = {}
    
    # Create pins DataFrame
    pins_data = []
    for pin in fabric_db['pins']['all']:
        pins_data.append({
            'pin_name': pin['name'],
            'side': pin['side'],
            'layer': pin['layer'],
            'x_um': pin['position']['x_um'],
            'y_um': pin['position']['y_um'],
            'direction': pin['direction'],
            'status': pin['status']
        })
    dataframes['pins'] = pd.DataFrame(pins_data)
    
    # Create cells DataFrame
    cells_data = []
    for cell in fabric_db['fabric_cells']['flat_list']:
        cell_row = {
            'tile_name': cell['tile_name'],
            'tile_x': cell['tile_x'],
            'tile_y': cell['tile_y'],
            'cell_name': cell['cell_name'],
            'cell_type': cell['cell_type'],
            'origin_x': cell['origin_x'],
            'origin_y': cell['origin_y'],
            'width_sites': cell['width_sites'],
            'width_um': cell['width_um'],
            'height_um': cell['height_um'],
            'orientation': cell['orientation'],
            'position_x': cell['position']['x'],
            'position_y': cell['position']['y']
        }
        
        # Add pin capacitances if available
        if 'pin_capacitances' in cell:
            # Flatten pin capacitances (could have multiple pins)
            pin_caps = cell['pin_capacitances']
            if pin_caps:
                # Store as JSON string or create separate columns for each pin
                cell_row['has_pin_capacitances'] = True
                cell_row['pin_capacitances_count'] = len(pin_caps)
            else:
                cell_row['has_pin_capacitances'] = False
                cell_row['pin_capacitances_count'] = 0
        else:
            cell_row['has_pin_capacitances'] = False
            cell_row['pin_capacitances_count'] = 0
        
        cells_data.append(cell_row)
    dataframes['cells'] = pd.DataFrame(cells_data)
    
    # Create tiles summary DataFrame
    tiles_data = []
    for tile_name, tile_data in fabric_db['fabric_cells']['by_tile'].items():
        tiles_data.append({
            'tile_name': tile_name,
            'tile_x': tile_data['tile_position']['x'],
            'tile_y': tile_data['tile_position']['y'],
            'cell_count': tile_data['cell_count']
        })
    dataframes['tiles'] = pd.DataFrame(tiles_data)
    
    # Create pin capacitances DataFrame (if available)
    if 'cell_pin_capacitances' in fabric_db:
        pin_caps_data = []
        for cell_type, pins in fabric_db['cell_pin_capacitances'].items():
            for pin_name, pin_info in pins.items():
                pin_caps_data.append({
                    'cell_type': cell_type,
                    'pin_name': pin_name,
                    'capacitance': pin_info.get('capacitance'),
                    'direction': pin_info.get('direction')
                })
        dataframes['pin_capacitances'] = pd.DataFrame(pin_caps_data)
    
    return dataframes


def main():
    """Main entry point for the fabric parser."""
    # Default paths
    fabric_dir = Path('fabric')
    fabric_path = fabric_dir / 'fabric.yaml'
    fabric_cells_path = fabric_dir / 'fabric_cells.yaml'
    pins_path = fabric_dir / 'pins.yaml'
    lib_path = fabric_dir / 'fabric.lib'
    output_path = Path('fabric_db.json')
    
    # Allow command-line arguments for custom paths
    if len(sys.argv) > 1:
        fabric_path = Path(sys.argv[1])
    if len(sys.argv) > 2:
        fabric_cells_path = Path(sys.argv[2])
    if len(sys.argv) > 3:
        pins_path = Path(sys.argv[3])
    if len(sys.argv) > 4:
        lib_path = Path(sys.argv[4])
    if len(sys.argv) > 5:
        output_path = Path(sys.argv[5])
    
    print(f"Parsing fabric metadata from: {fabric_path}")
    print(f"Parsing fabric cells from: {fabric_cells_path}")
    print(f"Parsing pins from: {pins_path}")
    print(f"Parsing pin capacitances from: {lib_path}")
    
    # Load and parse YAML files
    fabric_data = load_yaml(fabric_path)
    fabric_cells_data = load_yaml(fabric_cells_path)
    pins_data = load_yaml(pins_path)
    
    # Parse the data
    print("Parsing fabric metadata...")
    fabric_metadata = parse_fabric_metadata(fabric_data)
    
    print("Parsing fabric cells...")
    fabric_cells_info = parse_fabric_cells(fabric_cells_data, fabric_metadata)
    
    print("Parsing pins...")
    pins_info = parse_pins(pins_data)
    
    # Parse pin capacitances from LIB file
    print("Parsing pin capacitances from LIB file...")
    pin_capacitances = parse_lib_file(lib_path)
    if pin_capacitances:
        print(f"  Found pin capacitances for {len(pin_capacitances)} cell types")
    
    # Create unified fabric_db
    print("Creating unified fabric_db...")
    fabric_db = create_fabric_db(fabric_metadata, fabric_cells_info, pins_info, pin_capacitances)
    
    # Create pandas DataFrames
    print("Creating pandas DataFrames...")
    dataframes = create_dataframes(fabric_db)
    
    # Write JSON output (optional, can be disabled)
    print(f"Writing fabric_db to: {output_path}")
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(fabric_db, f, indent=2, ensure_ascii=False)
    
    # Save DataFrames to CSV files
    print("\nSaving DataFrames to CSV files...")
    base_path = output_path.parent if output_path.parent != Path('.') else Path('.')
    
    pins_csv = base_path / 'fabric_pins_df.csv'
    cells_csv = base_path / 'fabric_cells_df.csv'
    tiles_csv = base_path / 'fabric_tiles_df.csv'
    
    print(f"  Writing pins DataFrame to: {pins_csv}")
    dataframes['pins'].to_csv(pins_csv, index=False)
    
    print(f"  Writing cells DataFrame to: {cells_csv}")
    dataframes['cells'].to_csv(cells_csv, index=False)
    
    print(f"  Writing tiles DataFrame to: {tiles_csv}")
    dataframes['tiles'].to_csv(tiles_csv, index=False)
    
    if 'pin_capacitances' in dataframes:
        pin_caps_csv = base_path / 'fabric_pin_capacitances_df.csv'
        print(f"  Writing pin capacitances DataFrame to: {pin_caps_csv}")
        dataframes['pin_capacitances'].to_csv(pin_caps_csv, index=False)
    
    # Print statistics
    total_cells = len(fabric_cells_info['cells_flat'])
    total_tiles = fabric_cells_info['tile_count']
    total_pins = pins_info['pin_count']
    pins_by_side = {
        side: len(pins_info['pins_by_side'][side])
        for side in ['north', 'south', 'east', 'west']
    }
    
    print("\n" + "="*60)
    print("Fabric Database Statistics:")
    print("="*60)
    print(f"Total Cells:      {total_cells:,}")
    print(f"Total Tiles:      {total_tiles:,}")
    print(f"Total Pins:       {total_pins:,}")
    print(f"  - North:        {pins_by_side['north']:,}")
    print(f"  - South:        {pins_by_side['south']:,}")
    print(f"  - East:          {pins_by_side['east']:,}")
    print(f"  - West:          {pins_by_side['west']:,}")
    if pin_capacitances:
        print(f"Cell types with pin capacitances: {len(pin_capacitances)}")
    print("="*60)
    print(f"\nFabric database successfully created: {output_path}")
    
    # Display DataFrame summaries
    print("\n" + "="*60)
    print("DataFrame Summary:")
    print("="*60)
    print(f"Pins DataFrame:      {len(dataframes['pins']):,} rows × {len(dataframes['pins'].columns)} columns")
    print(f"Cells DataFrame:    {len(dataframes['cells']):,} rows × {len(dataframes['cells'].columns)} columns")
    print(f"Tiles DataFrame:    {len(dataframes['tiles']):,} rows × {len(dataframes['tiles'].columns)} columns")
    if 'pin_capacitances' in dataframes:
        print(f"Pin Capacitances:   {len(dataframes['pin_capacitances']):,} rows × {len(dataframes['pin_capacitances'].columns)} columns")
    print("="*60)
    
    return 0


if __name__ == '__main__':
    sys.exit(main())

