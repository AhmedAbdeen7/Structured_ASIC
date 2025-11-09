#!/usr/bin/env python3
"""
Display Fabric Database in Table Format

Shows various views of the fabric_db.json in readable table format.
"""

import json
import sys
from pathlib import Path
from typing import List, Dict, Any


def format_table(headers: List[str], rows: List[List[Any]], max_width: int = 120) -> str:
    """Format data as a simple text table."""
    # Calculate column widths
    col_widths = [len(str(h)) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            if i < len(col_widths):
                col_widths[i] = max(col_widths[i], len(str(cell)))
    
    # Limit column widths to prevent overflow
    total_width = sum(col_widths) + len(headers) * 3 + 1
    if total_width > max_width:
        excess = total_width - max_width
        for i in range(len(col_widths)):
            if col_widths[i] > 20:  # Only shrink columns wider than 20
                shrink = min(excess, col_widths[i] - 20)
                col_widths[i] -= shrink
                excess -= shrink
                if excess <= 0:
                    break
    
    # Create separator line
    sep = "+" + "+".join("-" * (w + 2) for w in col_widths) + "+"
    
    # Format header
    header_row = "|" + "|".join(f" {str(h):<{w}} " for h, w in zip(headers, col_widths)) + "|"
    
    # Format rows
    rows_str = []
    for row in rows:
        row_str = "|" + "|".join(
            f" {str(cell)[:w]:<{w}} " if len(str(cell)) <= w else f" {str(cell)[:w-3]}... "
            for cell, w in zip(row, col_widths)
        ) + "|"
        rows_str.append(row_str)
    
    # Combine
    result = [sep, header_row, sep]
    result.extend(rows_str)
    result.append(sep)
    
    return "\n".join(result)


def display_statistics(fabric_db: Dict[str, Any]):
    """Display database statistics in a table."""
    # Calculate statistics from fabric data
    total_cells = len(fabric_db['fabric_cells']['flat_list'])
    total_tiles = len(fabric_db['fabric_cells']['by_tile'])
    total_pins = len(fabric_db['pins']['all'])
    pins_by_side = {
        side: len(fabric_db['pins']['by_side'][side])
        for side in ['north', 'south', 'east', 'west']
    }
    
    print("\n" + "="*60)
    print("FABRIC DATABASE STATISTICS")
    print("="*60)
    
    headers = ["Metric", "Value"]
    rows = [
        ["Total Cells", f"{total_cells:,}"],
        ["Total Tiles", f"{total_tiles:,}"],
        ["Total Pins", f"{total_pins:,}"],
        ["", ""],
        ["Pins - North", f"{pins_by_side['north']:,}"],
        ["Pins - South", f"{pins_by_side['south']:,}"],
        ["Pins - East", f"{pins_by_side['east']:,}"],
        ["Pins - West", f"{pins_by_side['west']:,}"],
    ]
    
    print(format_table(headers, rows))
    print()


def display_sample_cells(fabric_db: Dict[str, Any], num_samples: int = 20):
    """Display sample cells in a table."""
    cells = fabric_db['fabric_cells']['flat_list']
    
    print("\n" + "="*120)
    print(f"SAMPLE CELLS (showing {min(num_samples, len(cells))} of {len(cells):,} total)")
    print("="*120)
    
    headers = ["Cell Name", "Tile", "Tile Pos (x,y)", "Position (um)", "Orientation"]
    rows = []
    
    for cell in cells[:num_samples]:
        rows.append([
            cell['name'],
            cell['tile'],
            f"({cell['tile_position']['x']}, {cell['tile_position']['y']})",
            f"({cell['position']['x']:.2f}, {cell['position']['y']:.2f})",
            cell['orientation']
        ])
    
    print(format_table(headers, rows, max_width=120))
    print()


def display_pins(fabric_db: Dict[str, Any], by_side: bool = True):
    """Display pins in table format."""
    pins = fabric_db['pins']
    
    if by_side:
        print("\n" + "="*100)
        print("PINS BY SIDE")
        print("="*100)
        
        for side in ['north', 'south', 'east', 'west']:
            side_pins = pins['by_side'][side]
            if not side_pins:
                continue
                
            print(f"\n{side.upper()} SIDE ({len(side_pins)} pins):")
            headers = ["Pin Name", "Layer", "Position (um)", "Direction", "Status"]
            rows = []
            
            for pin in side_pins:
                rows.append([
                    pin['name'],
                    pin['layer'],
                    f"({pin['position']['x_um']:.2f}, {pin['position']['y_um']:.2f})",
                    pin['direction'],
                    pin['status']
                ])
            
            print(format_table(headers, rows, max_width=100))
    else:
        print("\n" + "="*100)
        print(f"ALL PINS ({len(pins['all'])} total)")
        print("="*100)
        
        headers = ["Pin Name", "Side", "Layer", "Position (um)", "Direction", "Status"]
        rows = []
        
        for pin in pins['all']:
            rows.append([
                pin['name'],
                pin['side'],
                pin['layer'],
                f"({pin['position']['x_um']:.2f}, {pin['position']['y_um']:.2f})",
                pin['direction'],
                pin['status']
            ])
        
        print(format_table(headers, rows, max_width=100))
    
    print()


def display_tile_summary(fabric_db: Dict[str, Any], num_tiles: int = 20):
    """Display summary of tiles."""
    tiles = fabric_db['fabric_cells']['by_tile']
    
    print("\n" + "="*80)
    print(f"TILE SUMMARY (showing {min(num_tiles, len(tiles))} of {len(tiles):,} tiles)")
    print("="*80)
    
    headers = ["Tile Name", "Tile Position", "Cell Count"]
    rows = []
    
    # Sort tiles by name for consistent display
    sorted_tiles = sorted(tiles.items())[:num_tiles]
    
    for tile_name, tile_data in sorted_tiles:
        rows.append([
            tile_name,
            f"({tile_data['tile_position']['x']}, {tile_data['tile_position']['y']})",
            tile_data['cell_count']
        ])
    
    print(format_table(headers, rows, max_width=80))
    print()


def display_cells_by_tile(fabric_db: Dict[str, Any], tile_name: str, max_cells: int = 30):
    """Display all cells in a specific tile."""
    tiles = fabric_db['fabric_cells']['by_tile']
    
    if tile_name not in tiles:
        print(f"Error: Tile '{tile_name}' not found!")
        print(f"Available tiles: {', '.join(sorted(tiles.keys())[:10])}...")
        return
    
    tile_data = tiles[tile_name]
    cells = tile_data['cells']
    
    print("\n" + "="*100)
    print(f"CELLS IN TILE {tile_name} (showing {min(max_cells, len(cells))} of {len(cells)} cells)")
    print("="*100)
    
    headers = ["Cell Name", "Orientation", "Position (um)"]
    rows = []
    
    for cell in cells[:max_cells]:
        rows.append([
            cell.get('name', ''),
            cell.get('orient', 'N'),
            f"({cell.get('x', 0):.2f}, {cell.get('y', 0):.2f})"
        ])
    
    print(format_table(headers, rows, max_width=100))
    print()


def main():
    """Main entry point."""
    # Default path
    db_path = Path('fabric_db.json')
    
    if len(sys.argv) > 1:
        db_path = Path(sys.argv[1])
    
    if not db_path.exists():
        print(f"Error: Fabric database not found: {db_path}", file=sys.stderr)
        print("Run 'python fabric_parser.py' first to create the database.", file=sys.stderr)
        sys.exit(1)
    
    print(f"Loading fabric database from: {db_path}")
    with open(db_path, 'r', encoding='utf-8') as f:
        fabric_db = json.load(f)
    
    # Display all views
    display_statistics(fabric_db)
    display_sample_cells(fabric_db, num_samples=20)
    display_pins(fabric_db, by_side=True)
    display_tile_summary(fabric_db, num_tiles=20)
    
    # Interactive mode: ask user if they want to see a specific tile
    if len(sys.argv) <= 2:  # Only if not in batch mode
        print("\n" + "="*60)
        print("To view cells in a specific tile, run:")
        print(f"  python {sys.argv[0]} {db_path} <tile_name>")
        print(f"  Example: python {sys.argv[0]} {db_path} T0Y0")
        print("="*60)
    
    # If tile name provided, show that tile's cells
    if len(sys.argv) > 2:
        tile_name = sys.argv[2]
        display_cells_by_tile(fabric_db, tile_name)


if __name__ == '__main__':
    main()

