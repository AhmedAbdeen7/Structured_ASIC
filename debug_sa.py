#!/usr/bin/env python3
"""Debug SA to see what's happening with swaps"""

import sys
import json
from pathlib import Path
import random

# Add directories to path
parent_dir = Path(__file__).parent
sys.path.insert(0, str(parent_dir))
sys.path.insert(0, str(parent_dir / 'src'))

from simulated_annealing import swap_cells, delta_wire_length
from parse_design import parse_design, build_nets_by_cell
import placer

def load_yaml(file_path):
    import yaml
    with open(file_path, 'r') as f:
        return yaml.safe_load(f)

def main():
    print("="*80)
    print("DEBUGGING SA SWAP LOGIC")
    print("="*80)
    
    # Load placement
    with open('build/6502/6502_placement.map') as f:
        data = json.load(f)
        placement = {k: (v['x'], v['y']) for k, v in data['placement'].items()}
    
    # Load netlist
    design_file = Path('designs/6502_mapped.json')
    logical_db, _ = parse_design(str(design_file))
    nets_by_cell = build_nets_by_cell(logical_db)
    
    # Load fabric constraints
    fabric_file = parent_dir / 'fabric' / 'fabric.yaml'
    fabric_cells_file = parent_dir / 'fabric' / 'fabric_cells.yaml'
    fabric_data = load_yaml(fabric_file)
    fabric_cells_data = load_yaml(fabric_cells_file)
    slots_df_by_type = placer.load_fabric_slots_dataframe(fabric_cells_data, fabric_data)
    
    # Build valid types by position
    valid_types_by_position = {}
    for cell_type, df in slots_df_by_type.items():
        for _, row in df.iterrows():
            pos = (row['x'], row['y'])
            if pos not in valid_types_by_position:
                valid_types_by_position[pos] = set()
            valid_types_by_position[pos].add(cell_type)
    
    # Get cell types
    cell_types = {name: cell.cell_type for name, cell in logical_db.cells.items()}
    
    print(f"\nPlacement has {len(placement)} cells")
    print(f"Valid positions: {len(valid_types_by_position)}")
    
    # Try some random swaps to see what happens
    cell_list = list(placement.keys())
    print(f"\n{'='*80}")
    print("Testing 100 random swap attempts:")
    print(f"{'='*80}")
    
    same_type_rejected = 0
    diff_type_rejected = 0
    same_type_accepted = 0
    
    for i in range(100):
        cell1 = random.choice(cell_list)
        cell2 = random.choice(cell_list)
        
        if cell1 == cell2:
            continue
        
        type1 = cell_types.get(cell1)
        type2 = cell_types.get(cell2)
        
        # Try the swap
        swap_result = swap_cells(placement, cell1, cell2, None, 
                                valid_types_by_position, cell_types)
        
        if type1 == type2:
            if swap_result:
                same_type_accepted += 1
                # Undo the swap
                swap_cells(placement, cell1, cell2, None, None, None)
            else:
                same_type_rejected += 1
        else:
            if not swap_result:
                diff_type_rejected += 1
    
    print(f"\nResults:")
    print(f"  Same-type swaps ACCEPTED: {same_type_accepted}")
    print(f"  Same-type swaps REJECTED: {same_type_rejected}")
    print(f"  Different-type swaps rejected: {diff_type_rejected}")
    
    if same_type_accepted == 0:
        print("\n❌ PROBLEM: Even same-type swaps are being rejected!")
        print("   Let me check a specific example...")
        
        # Find two cells of the same type
        from collections import defaultdict
        cells_by_type = defaultdict(list)
        for cell, ctype in cell_types.items():
            if cell in placement:
                cells_by_type[ctype].append(cell)
        
        # Pick NAND cells (most common)
        nand_type = 'sky130_fd_sc_hd__nand2_2'
        if nand_type in cells_by_type and len(cells_by_type[nand_type]) >= 2:
            c1, c2 = cells_by_type[nand_type][:2]
            print(f"\n  Testing swap between two {nand_type} cells:")
            print(f"    Cell1: {c1} at {placement[c1]}")
            print(f"    Cell2: {c2} at {placement[c2]}")
            
            pos1 = placement[c1]
            pos2 = placement[c2]
            print(f"    Position1 allows: {valid_types_by_position.get(pos1, 'NOT IN MAP')}")
            print(f"    Position2 allows: {valid_types_by_position.get(pos2, 'NOT IN MAP')}")
            
            result = swap_cells(placement, c1, c2, None, valid_types_by_position, cell_types)
            print(f"    Swap result: {result}")

if __name__ == '__main__':
    main()

