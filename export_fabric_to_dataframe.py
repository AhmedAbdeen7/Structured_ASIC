#!/usr/bin/env python3
"""
Export Fabric Database to Pandas DataFrame Format (CSV)

Converts fabric_db.json to a flat tabular format suitable for pandas DataFrame.
"""

import json
import sys
import pandas as pd
from pathlib import Path


def export_cells_to_dataframe(fabric_db: dict) -> pd.DataFrame:
    """Export fabric cells to a flat DataFrame format."""
    cells_flat = fabric_db['fabric_cells']['flat_list']
    
    # Convert to flat list of dictionaries matching the desired format
    rows = []
    for cell in cells_flat:
        rows.append({
            'tile_name': cell['tile'],
            'tile_x': cell['tile_position']['x'],
            'tile_y': cell['tile_position']['y'],
            'cell_name': cell['name'],
            'cell_orient': cell['orientation'],
            'cell_x': cell['position']['x'],
            'cell_y': cell['position']['y'],
            'cell_width_um': cell.get('width_um', 0.46),
            'cell_height_um': cell.get('height_um', 2.72)
        })
    
    df = pd.DataFrame(rows)
    return df


def export_pins_to_dataframe(fabric_db: dict) -> pd.DataFrame:
    """Export pins to a flat DataFrame format."""
    pins_all = fabric_db['pins']['all']
    
    rows = []
    for pin in pins_all:
        rows.append({
            'pin_name': pin['name'],
            'side': pin['side'],
            'layer': pin['layer'],
            'pin_x': pin['position']['x_um'],
            'pin_y': pin['position']['y_um'],
            'direction': pin['direction'],
            'status': pin['status']
        })
    
    df = pd.DataFrame(rows)
    return df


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
    
    # Export cells
    print("Exporting cells to DataFrame format...")
    cells_df = export_cells_to_dataframe(fabric_db)
    
    # Export pins
    print("Exporting pins to DataFrame format...")
    pins_df = export_pins_to_dataframe(fabric_db)
    
    # Save to CSV files
    cells_csv = db_path.parent / 'fabric_cells.csv'
    pins_csv = db_path.parent / 'fabric_pins.csv'
    
    print(f"\nWriting cells to: {cells_csv}")
    cells_df.to_csv(cells_csv, index=False)
    
    print(f"Writing pins to: {pins_csv}")
    pins_df.to_csv(pins_csv, index=False)
    
    # Display summary
    print("\n" + "="*60)
    print("DataFrame Export Summary:")
    print("="*60)
    print(f"Cells DataFrame: {len(cells_df):,} rows × {len(cells_df.columns)} columns")
    print(f"  Columns: {', '.join(cells_df.columns)}")
    print(f"\nPins DataFrame: {len(pins_df):,} rows × {len(pins_df.columns)} columns")
    print(f"  Columns: {', '.join(pins_df.columns)}")
    print("\n" + "="*60)
    print("\nFirst few rows of cells DataFrame:")
    print(cells_df.head(10))
    print("\nFirst few rows of pins DataFrame:")
    print(pins_df.head(10))
    
    return 0


if __name__ == '__main__':
    sys.exit(main())

