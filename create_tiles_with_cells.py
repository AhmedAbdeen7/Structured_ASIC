#!/usr/bin/env python3
"""
Create JSON file with tiles and their corresponding cells, including:
- Cell types from fabric_cells.yaml
- Cell width and height from fabric.yaml
- Pin capacitances from fabric.lib
- Pin capacitances from pins.yaml
"""

import yaml
import json
import sys
import re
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


def parse_lib_file(lib_path: Path) -> Dict[str, Dict[str, Any]]:
    """
    Parse LIB file to extract pin capacitances for each cell type.
    
    Returns a dictionary mapping cell_type -> {pin_name: capacitance_value}
    """
    pin_capacitances = {}
    
    try:
        with open(lib_path, 'r', encoding='utf-8') as f:
            content = f.read()
    except FileNotFoundError:
        print(f"Warning: LIB file not found: {lib_path}", file=sys.stderr)
        return pin_capacitances
    
    # Pattern to match cell definitions
    # Matches: cell ("cell_name") { ... }
    cell_pattern = r'cell\s*\(["\']?([^"\']+)["\']?\)\s*\{'
    
    # Find all cell definitions
    cell_matches = list(re.finditer(cell_pattern, content, re.IGNORECASE))
    
    for i, cell_match in enumerate(cell_matches):
        cell_name = cell_match.group(1).strip()
        start_pos = cell_match.end()
        
        # Find the end of this cell block (next cell or closing brace)
        if i + 1 < len(cell_matches):
            end_pos = cell_matches[i + 1].start()
        else:
            # Last cell, find the closing brace of the library
            end_pos = content.rfind('}', start_pos)
        
        cell_content = content[start_pos:end_pos]
        
        # Extract pin capacitances from this cell
        cell_pins = {}
        
        # Pattern to match pin definitions with capacitance
        # Matches: pin ("pin_name") { ... capacitance : value; ... }
        pin_pattern = r'pin\s*\(["\']?([^"\']+)["\']?\)\s*\{([^}]+)\}'
        
        pin_matches = re.finditer(pin_pattern, cell_content, re.IGNORECASE | re.DOTALL)
        
        for pin_match in pin_matches:
            pin_name = pin_match.group(1).strip()
            pin_content = pin_match.group(2)
            
            # Extract capacitance value
            cap_match = re.search(r'capacitance\s*:\s*([0-9.]+)', pin_content, re.IGNORECASE)
            if cap_match:
                capacitance = float(cap_match.group(1))
                cell_pins[pin_name] = {
                    'capacitance': capacitance,
                    'direction': self._extract_direction(pin_content)
                }
            else:
                # Pin without capacitance (output pins typically)
                cell_pins[pin_name] = {
                    'capacitance': None,
                    'direction': self._extract_direction(pin_content)
                }
        
        if cell_pins:
            pin_capacitances[cell_name] = cell_pins
    
    return pin_capacitances


def _extract_direction(pin_content: str) -> Optional[str]:
    """Extract direction from pin content."""
    dir_match = re.search(r'direction\s*:\s*["\']?([^"\';]+)["\']?', pin_content, re.IGNORECASE)
    if dir_match:
        return dir_match.group(1).strip().lower()
    return None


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


def get_cell_dimensions(cell_type: str, cell_definitions: Dict[str, Any],
                        site_width_um: float, site_height_um: float) -> Dict[str, float]:
    """Get cell width and height in microns."""
    cell_def = cell_definitions.get(cell_type, {})
    width_sites = cell_def.get('width_sites', 1)
    
    width_um = width_sites * site_width_um
    height_um = site_height_um  # Standard single-height cells
    
    return {
        'width_um': width_um,
        'height_um': height_um,
        'width_sites': width_sites
    }


def create_tiles_with_cells(fabric_data: Dict[str, Any],
                            fabric_cells_data: Dict[str, Any],
                            pins_data: Dict[str, Any],
                            pin_capacitances: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    """
    Create JSON structure with tiles and their cells, including dimensions and pin capacitances.
    """
    # Extract fabric metadata
    fabric_info = fabric_data.get('fabric_info', {})
    site_dims = fabric_info.get('site_dimensions_um', {})
    site_width_um = site_dims.get('width', 0.46)
    site_height_um = site_dims.get('height', 2.72)
    
    cell_definitions = fabric_data.get('cell_definitions', {})
    tile_definition = fabric_data.get('tile_definition', {})
    
    # Build template to cell_type mapping
    template_map = build_template_to_celltype_map(tile_definition)
    
    # Handle fabric_cells structure
    if 'fabric_cells_by_tile' in fabric_cells_data:
        cells_data = fabric_cells_data['fabric_cells_by_tile']
    else:
        cells_data = fabric_cells_data
    
    tiles = cells_data.get('tiles', {})
    
    # Build the output structure
    output = {
        'metadata': {
            'fabric_info': fabric_info,
            'site_dimensions_um': site_dims,
            'units': {
                'coords': 'microns',
                'capacitance': 'pF'
            }
        },
        'tiles': {}
    }
    
    # Process each tile
    for tile_name, tile_data in tiles.items():
        tile_x = tile_data.get('x', 0)
        tile_y = tile_data.get('y', 0)
        cells = tile_data.get('cells', [])
        
        tile_cells = []
        
        for cell in cells:
            cell_name = cell.get('name', '')
            
            # Extract template name from cell name (format: T0Y0__R0_TAP_0)
            if '__' in cell_name:
                template_name = cell_name.split('__', 1)[1]
            else:
                template_name = cell_name
            
            # Get cell type from template map
            cell_type = template_map.get(template_name, '')
            
            if not cell_type:
                # Try to infer from name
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
            
            # Get cell dimensions
            dims = get_cell_dimensions(cell_type, cell_definitions, site_width_um, site_height_um)
            
            # Get pin capacitances for this cell type
            cell_pin_caps = pin_capacitances.get(cell_type, {})
            
            # Build cell entry
            cell_entry = {
                'name': cell_name,
                'template_name': template_name,
                'cell_type': cell_type,
                'width_um': dims['width_um'],
                'height_um': dims['height_um'],
                'width_sites': dims['width_sites'],
                'position': {
                    'x': cell.get('x', 0),
                    'y': cell.get('y', 0)
                },
                'orientation': cell.get('orient', 'N'),
                'pin_capacitances': cell_pin_caps
            }
            
            tile_cells.append(cell_entry)
        
        output['tiles'][tile_name] = {
            'tile_position': {
                'x': tile_x,
                'y': tile_y
            },
            'cells': tile_cells,
            'cell_count': len(tile_cells)
        }
    
    # Add pin information from pins.yaml
    pin_placement = pins_data.get('pin_placement', {})
    pins = pin_placement.get('pins', [])
    
    output['pins'] = []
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
            # Note: pins.yaml doesn't contain capacitance values
            # If you have pin capacitances elsewhere, add them here
        }
        output['pins'].append(pin_entry)
    
    return output


def main():
    """Main entry point."""
    # Default paths
    fabric_dir = Path('fabric')
    fabric_path = fabric_dir / 'fabric.yaml'
    fabric_cells_path = fabric_dir / 'fabric_cells.yaml'
    pins_path = fabric_dir / 'pins.yaml'
    lib_path = fabric_dir / 'fabric.lib'
    output_path = Path('fabric_tiles_with_cells.json')
    
    # Allow command-line arguments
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
    
    print(f"Loading fabric metadata from: {fabric_path}")
    print(f"Loading fabric cells from: {fabric_cells_path}")
    print(f"Loading pins from: {pins_path}")
    print(f"Loading pin capacitances from: {lib_path}")
    
    # Load YAML files
    fabric_data = load_yaml(fabric_path)
    fabric_cells_data = load_yaml(fabric_cells_path)
    pins_data = load_yaml(pins_path)
    
    # Parse LIB file for pin capacitances
    print("Parsing pin capacitances from LIB file...")
    pin_capacitances = parse_lib_file(lib_path)
    print(f"Found pin capacitances for {len(pin_capacitances)} cell types")
    
    # Create the output structure
    print("Creating tiles with cells structure...")
    output = create_tiles_with_cells(fabric_data, fabric_cells_data, pins_data, pin_capacitances)
    
    # Write output
    print(f"Writing output to: {output_path}")
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    
    # Print statistics
    total_tiles = len(output['tiles'])
    total_cells = sum(tile['cell_count'] for tile in output['tiles'].values())
    total_pins = len(output['pins'])
    
    print("\n" + "="*60)
    print("Output Statistics:")
    print("="*60)
    print(f"Total Tiles:      {total_tiles:,}")
    print(f"Total Cells:      {total_cells:,}")
    print(f"Total Pins:       {total_pins:,}")
    print(f"Cell types with pin capacitances: {len(pin_capacitances)}")
    print("="*60)
    print(f"\nOutput successfully created: {output_path}")
    
    return 0


if __name__ == '__main__':
    sys.exit(main())

