#!/usr/bin/env python3
"""Quick check of fabric_db.json structure"""
import json

with open('fabric_db.json', 'r') as f:
    data = json.load(f)

print("="*60)
print("FABRIC_DB.JSON STRUCTURE SUMMARY")
print("="*60)
print("\n1. Top-level keys:")
print(f"   {list(data.keys())}")

print("\n2. Metadata structure:")
print(f"   {list(data['metadata'].keys())}")

print("\n3. Fabric cells structure:")
print(f"   {list(data['fabric_cells'].keys())}")
print(f"   - by_tile: {len(data['fabric_cells']['by_tile'])} tiles")
print(f"   - flat_list: {len(data['fabric_cells']['flat_list'])} cells")

print("\n4. Pins structure:")
print(f"   {list(data['pins'].keys())}")
print(f"   - all: {len(data['pins']['all'])} pins")
print(f"   - by_side: {list(data['pins']['by_side'].keys())}")

print("\n5. Pin capacitances:")
if 'cell_pin_capacitances' in data:
    print(f"   Found pin capacitances for {len(data['cell_pin_capacitances'])} cell types")
    print(f"   Cell types: {list(data['cell_pin_capacitances'].keys())}")
else:
    print("   Not found")

print("\n" + "="*60)
print("SAMPLE DATA")
print("="*60)

# Sample tile
tile_name = 'T0Y0'
tile = data['fabric_cells']['by_tile'][tile_name]
print(f"\nSample Tile: {tile_name}")
print(f"  Position: {tile['tile_position']}")
print(f"  Cell count: {tile['cell_count']}")
print(f"  First cell: {tile['cells'][0]['name']}")

# Find a cell with pin capacitances
cell_with_caps = None
for cell in tile['cells']:
    if 'pin_capacitances' in cell:
        cell_with_caps = cell
        break

if cell_with_caps:
    print(f"\n  Cell with pin capacitances: {cell_with_caps['name']}")
    print(f"  Pin capacitances: {list(cell_with_caps['pin_capacitances'].keys())}")

# Sample flat_list cell
flat_cell = data['fabric_cells']['flat_list'][0]
print(f"\nSample Flat List Cell:")
print(f"  Keys: {list(flat_cell.keys())}")
print(f"  Cell type: {flat_cell.get('cell_type', 'N/A')}")
print(f"  Dimensions: width_um={flat_cell.get('width_um', 'N/A')}, height_um={flat_cell.get('height_um', 'N/A')}")
print(f"  Has pin_capacitances: {'pin_capacitances' in flat_cell}")

# Find a flat cell with pin capacitances
flat_cell_with_caps = None
for cell in data['fabric_cells']['flat_list'][:100]:  # Check first 100
    if 'pin_capacitances' in cell:
        flat_cell_with_caps = cell
        break

if flat_cell_with_caps:
    print(f"\n  Flat cell with pin capacitances: {flat_cell_with_caps['cell_name']}")
    print(f"  Cell type: {flat_cell_with_caps['cell_type']}")
    print(f"  Pin capacitances: {list(flat_cell_with_caps['pin_capacitances'].keys())}")

print("\n" + "="*60)

