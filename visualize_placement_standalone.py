#!/usr/bin/env python3
"""
Standalone placement visualization script.

This script can generate heatmaps and net length histograms from existing placement files.

Usage:
    python src/visualize_placement_standalone.py <design_name> [--heatmap-only] [--histogram-only]
    
Examples:
    python src/visualize_placement_standalone.py 6502                    # Generate both heatmap and histogram
    python src/visualize_placement_standalone.py 6502 --heatmap-only     # Generate only heatmap
    python src/visualize_placement_standalone.py 6502 --histogram-only    # Generate only histogram
"""

import sys
import os
import json
import argparse
from pathlib import Path

# Setup paths
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, parent_dir)
sys.path.insert(0, os.path.join(parent_dir, 'src'))

from visualize_placement import (
    create_density_heatmap,
    create_net_length_histogram,
    load_fabric_dimensions,
    get_position
)
from parse_design import parse_design, build_nets_by_cell


def load_placement_from_map(map_file: Path) -> dict:
    """
    Load placement data from a .map file (JSON or plain text format).
    
    Args:
        map_file: Path to .map file
        
    Returns:
        dict: Placement dictionary {cell_name: {slot_name, x, y, cell_type}}
    """
    if not map_file.exists():
        raise FileNotFoundError(f"Placement file not found: {map_file}")
    
    # Check if it's plain text format (logical -> physical)
    with open(map_file, 'r') as f:
        first_line = f.readline().strip()
        f.seek(0)  # Reset to beginning
    
    # Try plain text format first
    if first_line.startswith('#') or '->' in first_line:
        return load_placement_map_text(map_file)
    
    # Try JSON format
    try:
        with open(map_file, 'r') as f:
            data = json.load(f)
        
        # Extract placement dictionary
        placement = {}
        if 'placement' in data:
            placement = data['placement']
        else:
            # If the file is just the placement dict itself
            placement = data
        
        return placement
    except json.JSONDecodeError:
        # Not JSON, try plain text
        return load_placement_map_text(map_file)


def load_placement_map_text(map_file: Path) -> dict:
    """
    Load placement from plain text .map file format: logical_instance_name -> physical_slot_name
    
    This function needs to reconstruct placement info from slot names by looking up
    slot coordinates from fabric data.
    """
    import yaml
    
    placement = {}
    
    # Load fabric data to get slot positions
    fabric_dir = Path('fabric')
    fabric_cells_path = fabric_dir / 'fabric_cells.yaml'
    
    slot_positions = {}
    if fabric_cells_path.exists():
        try:
            with open(fabric_cells_path, 'r') as f:
                fabric_cells_data = yaml.safe_load(f)
            
            if 'fabric_cells_by_tile' in fabric_cells_data:
                data = fabric_cells_data['fabric_cells_by_tile']
            else:
                data = fabric_cells_data
            
            tiles = data.get('tiles', {})
            for tile_name, tile_data in tiles.items():
                cells = tile_data.get('cells', [])
                for cell in cells:
                    cell_name = cell.get('name', '')
                    x = cell.get('x', 0.0)
                    y = cell.get('y', 0.0)
                    slot_positions[cell_name] = (x, y)
        except Exception as e:
            print(f"Warning: Could not load fabric slot positions: {e}")
    
    # Read .map file
    with open(map_file, 'r') as f:
        for line in f:
            line = line.strip()
            # Skip comments and empty lines
            if not line or line.startswith('#'):
                continue
            
            # Parse: logical_name -> physical_slot_name
            if '->' in line:
                parts = line.split('->', 1)
                if len(parts) == 2:
                    logical_name = parts[0].strip()
                    physical_slot = parts[1].strip()
                    
                    # Get position from fabric data if available
                    x, y = slot_positions.get(physical_slot, (0.0, 0.0))
                    
                    placement[logical_name] = {
                        'slot_name': physical_slot,
                        'x': x,
                        'y': y,
                        'cell_type': None  # Will be filled if needed
                    }
    
    return placement
    
    print(f"Loaded {len(placement)} placed cells from {map_file}")
    return placement


def main():
    parser = argparse.ArgumentParser(
        description='Generate placement visualizations (heatmap and net length histogram)',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python src/visualize_placement_standalone.py 6502
  python src/visualize_placement_standalone.py 6502 --heatmap-only
  python src/visualize_placement_standalone.py 6502 --histogram-only
        """
    )
    
    parser.add_argument('design', help='Design name (e.g., 6502, aes_128, arith, z80)')
    parser.add_argument('--heatmap-only', action='store_true',
                       help='Generate only the density heatmap')
    parser.add_argument('--histogram-only', action='store_true',
                       help='Generate only the net length histogram')
    
    args = parser.parse_args()
    
    design_name = args.design
    design_json = Path(f'designs/{design_name}_mapped.json')
    map_file = Path(f'build/{design_name}/{design_name}.map')
    
    if not design_json.exists():
        print(f"Error: Design file not found: {design_json}")
        sys.exit(1)
    
    if not map_file.exists():
        print(f"Error: Placement file not found: {map_file}")
        print(f"Please run the placer first to generate: {map_file}")
        sys.exit(1)
    
    print("="*80)
    print(f"Placement Visualization for Design: {design_name}")
    print("="*80)
    
    # Load placement
    print("\nLoading placement data...")
    placement = load_placement_from_map(map_file)
    
    # Load fabric dimensions
    print("Loading fabric dimensions...")
    die_w, die_h = load_fabric_dimensions()
    
    # Determine what to generate
    generate_heatmap = not args.histogram_only
    generate_histogram = not args.heatmap_only
    
    # Generate heatmap
    if generate_heatmap:
        print("\n" + "="*80)
        print("Generating Density Heatmap")
        print("="*80)
        heatmap_path = Path(f'build/{design_name}/{design_name}_density.png')
        create_density_heatmap(placement, heatmap_path, design_name, die_w, die_h)
    
    # Generate histogram
    if generate_histogram:
        print("\n" + "="*80)
        print("Generating Net Length Histogram")
        print("="*80)
        
        # Load design to get net information
        print("Loading design netlist...")
        logical_db, _ = parse_design(design_json)
        nets_by_cell = build_nets_by_cell(logical_db)
        
        histogram_path = Path(f'build/{design_name}/{design_name}_net_length.png')
        create_net_length_histogram(placement, nets_by_cell, histogram_path, design_name)
    
    print("\n" + "="*80)
    print("Done!")
    print("="*80)


if __name__ == '__main__':
    main()

