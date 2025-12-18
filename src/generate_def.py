#!/usr/bin/env python3
"""
Phase 4: DEF File Generation

This script generates a DEF (Design Exchange Format) file from:
- Pin placement (pins.yaml)
- Component placement (from placement JSON file)

Usage: python generate_def.py --design_name <name> [options]
Example: python generate_def.py --design_name 6502
"""

import yaml
import argparse
import os
import json
from pathlib import Path


def parse_pins_yaml(pins_file):
    """Parse pins.yaml to extract pin information"""
    with open(pins_file, 'r') as f:
        pins_data = yaml.safe_load(f)
    
    die_width = pins_data['pin_placement']['die']['width_um']
    die_height = pins_data['pin_placement']['die']['height_um']
    dbu_per_micron = pins_data['pin_placement']['units']['dbu_per_micron']
    pins = []
    for pin in pins_data['pin_placement']['pins']:
        pins.append({
            'name': pin['name'],
            'direction': pin['direction'],
            'x': int(pin['x_um'] * dbu_per_micron),
            'y': int(pin['y_um'] * dbu_per_micron),
            'layer': pin['layer']
        })
    return die_width, die_height, dbu_per_micron, pins


def load_placement(placement_file):
    """Load placement from JSON file (handles both placer and SA formats)"""
    with open(placement_file, 'r') as f:
        data = json.load(f)
    
    # Handle different placement file formats
    if 'placement' in data:
        # Format from placer.py: {placement: {...}}
        placement = data['placement']
    elif 'metadata' in data and 'placement' in data:
        # Format from SA: {metadata: {...}, placement: {...}}
        placement = data['placement']
    elif isinstance(data, dict):
        # Check if it's a direct placement dict
        first_val = next(iter(data.values())) if data else {}
        if isinstance(first_val, dict) and ('x' in first_val or 'slot_name' in first_val):
            # Format: {cell_name: {x, y, slot_name, ...}}
            placement = data
        else:
            raise ValueError("Unknown placement file format")
    else:
        raise ValueError("Unknown placement file format")
    
    return placement


def get_cell_orientation(fabric_cells_data, slot_name):
    """Get cell orientation from fabric_cells.yaml based on slot name"""
    if 'fabric_cells_by_tile' in fabric_cells_data:
        tiles = fabric_cells_data['fabric_cells_by_tile'].get('tiles', {})
    else:
        tiles = fabric_cells_data.get('tiles', {})
    
    for tile_name, tile_data in tiles.items():
        for cell in tile_data.get('cells', []):
            if cell.get('name') == slot_name:
                return cell.get('orient', 'N')
    
    # Default orientation if not found
    return 'N'


def parse_placed_components(placement_file, fabric_cells_file, dbu_per_micron):
    """Parse placed components from placement file"""
    placement = load_placement(placement_file)
    
    # Load fabric cells to get orientations
    with open(fabric_cells_file, 'r') as f:
        fabric_data = yaml.safe_load(f)
    
    components = []
    for cell_name, place_info in placement.items():
        # Handle different placement formats
        if isinstance(place_info, tuple) and len(place_info) == 2:
            # SA format: (x, y)
            x = place_info[0]
            y = place_info[1]
            slot_name = cell_name  # Use cell name as slot name
            cell_type = None  # Will need to be looked up
        elif isinstance(place_info, dict):
            # Placer format: {x, y, slot_name, cell_type, ...}
            x = place_info.get('x', 0)
            y = place_info.get('y', 0)
            slot_name = place_info.get('slot_name', cell_name)
            cell_type = place_info.get('cell_type')
        else:
            continue
        
        # Get orientation from fabric_cells.yaml
        orient = get_cell_orientation(fabric_data, slot_name)
        
        # Convert to DBU coordinates
        x_dbu = int(x * dbu_per_micron)
        y_dbu = int(y * dbu_per_micron)
        
        components.append({
            'name': cell_name,
            'type': cell_type or 'UNKNOWN',  # Use cell_type from placement if available
            'x': x_dbu,
            'y': y_dbu,
            'orient': orient
        })
    
    return components


def generate_def_file(design_name, output_dir, die_width, die_height, dbu_per_micron, pins, components):
    """Generate DEF file with pins and components"""
    os.makedirs(output_dir, exist_ok=True)
    output_file = os.path.join(output_dir, f"{design_name}_fixed.def")
    
    # Define a default pin size (e.g., 0.2um box around center)
    half_pin_w = int(0.1 * dbu_per_micron)
    
    with open(output_file, 'w') as f:
        f.write("VERSION 5.8 ;\n")
        f.write("DIVIDERCHAR \"/\" ;\n")
        f.write("BUSBITCHARS \"[]\" ;\n")
        f.write(f"UNITS DISTANCE MICRONS {dbu_per_micron} ;\n")
        f.write(f"DIEAREA ( 0 0 ) ( {int(die_width * dbu_per_micron)} {int(die_height * dbu_per_micron)} ) ;\n")
        
        f.write(f"PINS {len(pins)} ;\n")
        for pin in pins:
            f.write(f"- {pin['name']} + NET {pin['name']} + DIRECTION {pin['direction']} + USE SIGNAL\n")
            f.write(f"  + FIXED ( {pin['x']} {pin['y']} ) N\n")
            # Create a valid rectangle for the pin layer, not a 0-area point
            f.write(f"  + LAYER {pin['layer']} ( {pin['x'] - half_pin_w} {pin['y'] - half_pin_w} ) ( {pin['x'] + half_pin_w} {pin['y'] + half_pin_w} )\n")
            f.write(f" ;\n")
        f.write("END PINS\n\n")
        
        f.write(f"COMPONENTS {len(components)} ;\n")
        for comp in components:
            f.write(f"- {comp['name']} {comp['type']}\n")
            f.write(f"  + FIXED ( {comp['x']} {comp['y']} ) {comp['orient']} ;\n")
        f.write("END COMPONENTS\n\n")
        
        f.write("END DESIGN\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate a DEF file for structured ASIC placement.")
    parser.add_argument("--design_name", required=True, help="Name of the design.")
    parser.add_argument("--pins_yaml", default="fabric/pins.yaml", help="Path to the pins.yaml file.")
    parser.add_argument("--fabric_cells_yaml", default="fabric/fabric_cells.yaml", help="Path to the fabric_cells.yaml file.")
    parser.add_argument("--placement_file", help="Path to placement JSON file. If not provided, will look in build/<design_name>/")
    parser.add_argument("--output_dir", default="build/", help="Output directory for the DEF file.")
    
    args = parser.parse_args()
    
    # Create design-specific output directory
    design_output_dir = os.path.join(args.output_dir, args.design_name)
    
    # Parse pins
    die_width, die_height, dbu_per_micron, pins = parse_pins_yaml(args.pins_yaml)
    
    # Determine placement file path
    if args.placement_file:
        placement_file = args.placement_file
    else:
        # Try SA placement first, then fall back to regular placement
        sa_placement = os.path.join(design_output_dir, f"{args.design_name}_simulated_annealing_placement.json")
        regular_placement = os.path.join(design_output_dir, f"{args.design_name}_placement.json")
        
        if os.path.exists(sa_placement):
            placement_file = sa_placement
            print(f"Using SA placement: {placement_file}")
        elif os.path.exists(regular_placement):
            placement_file = regular_placement
            print(f"Using regular placement: {placement_file}")
        else:
            print(f"Error: No placement file found. Expected one of:")
            print(f"  - {sa_placement}")
            print(f"  - {regular_placement}")
            exit(1)
    
    # Parse placed components
    components = parse_placed_components(placement_file, args.fabric_cells_yaml, dbu_per_micron)
    
    # Generate DEF file
    generate_def_file(args.design_name, design_output_dir, die_width, die_height, dbu_per_micron, pins, components)
    print(f"Generated {design_output_dir}/{args.design_name}_fixed.def")

