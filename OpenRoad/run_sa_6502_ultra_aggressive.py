#!/usr/bin/env python3
"""
ULTRA-aggressive SA for 6502: 10x higher temperature to force exploration
"""

import sys
import json
from pathlib import Path

# Add directories to path
parent_dir = Path(__file__).parent
sys.path.insert(0, str(parent_dir))
sys.path.insert(0, str(parent_dir / 'src'))

from simulated_annealing import simulated_annealing, normalize_nets_to_tuples
import placer
from placer import load_fabric_slots_dataframe
from parse_design import parse_design, build_nets_by_cell

def main():
    design_name = '6502'
    build_dir = Path('build') / design_name
    
    print("="*80)
    print(f"ULTRA-AGGRESSIVE Simulated Annealing for {design_name}")
    print("Strategy: 10x higher temperature for maximum exploration")
    print("="*80)
    
    # Step 1: Run placer to get initial placement
    print("\nStep 1: Running placer to get initial placement...")
    sys.argv = ['placer.py', design_name]
    placer.main()
    
    # Load placement
    placement_file = build_dir / f'{design_name}_placement.map'
    with open(placement_file) as f:
        data = json.load(f)
        placement_map = data['placement']
    
    print(f"  Loaded {len(placement_map)} placed cells")
    
    # Parse design from MAPPED JSON (not Verilog!)
    print("\nStep 2: Parsing design netlist...")
    design_file = Path('designs') / f'{design_name}_mapped.json'
    logical_db, _ = parse_design(str(design_file))
    nets_by_cell = build_nets_by_cell(logical_db)
    # CRITICAL: Normalize nets to tuples for SA performance!
    nets_by_cell = normalize_nets_to_tuples(nets_by_cell)
    print(f"  Built connectivity for {len(logical_db.cells)} cells")
    
    # Load fabric constraints
    print("\nStep 3: Loading fabric constraints...")
    fabric_file = parent_dir / 'fabric' / 'fabric.yaml'
    fabric_cells_file = parent_dir / 'fabric' / 'fabric_cells.yaml'
    
    def load_yaml(file_path):
        import yaml
        with open(file_path, 'r') as f:
            return yaml.safe_load(f)
    
    fabric_data = load_yaml(fabric_file)
    fabric_cells_data = load_yaml(fabric_cells_file)
    slots_df_by_type = placer.load_fabric_slots_dataframe(fabric_cells_data, fabric_data)
    
    # Convert to dict format
    slots_by_type = {}
    all_slots_count = 0
    for cell_type, df in slots_df_by_type.items():
        slots_by_type[cell_type] = df.to_dict('records')
        all_slots_count += len(df)
    
    # Build position to types map
    valid_types_by_position = {}
    for cell_type, slots_list in slots_by_type.items():
        for slot in slots_list:
            pos = (slot['x'], slot['y'])
            if pos not in valid_types_by_position:
                valid_types_by_position[pos] = set()
            valid_types_by_position[pos].add(cell_type)
    
    print(f"  Loaded {len(valid_types_by_position)} slot positions")
    
    # Extract cell types
    cell_types = {name: info['cell_type'] for name, info in placement_map.items()}
    
    # Run ULTRA-aggressive SA
    print("\n" + "="*80)
    print("Step 4: Running ULTRA-AGGRESSIVE simulated annealing...")
    print("="*80)
    print("  Strategy: 10x higher temperature, MUCH more exploration")
    print()
    print("  Parameters:")
    print("    T_initial: 2,000,000 (10x higher!)")
    print("    T_final: 0.001")
    print("    alpha: 0.995 (even slower cooling)")
    print("    This will take 10-15 minutes...")
    print()
    
    # Convert to (x,y) format
    initial_placement = {name: (info['x'], info['y']) 
                        for name, info in placement_map.items()}
    
    optimized_placement = simulated_annealing(
        placement=initial_placement,
        nets_by_cell=nets_by_cell,
        valid_types_by_position=valid_types_by_position,
        cell_types=cell_types,
        T_initial=2_000_000,  # 10x HIGHER!
        T_final=0.001,
        alpha=0.995,  # Even slower cooling
        P_refine=0.7,
        P_explore=0.3
    )
    
    # Build position to slot name mapping
    print("\n" + "="*80)
    print("Step 5: Saving optimized placement...")
    print("="*80)
    pos_to_slot = {}
    for cell_type, slots_list in slots_by_type.items():
        for slot in slots_list:
            pos = (slot['x'], slot['y'])
            pos_to_slot[pos] = slot['name']
    
    # Save with slot_name
    optimized_map = {}
    for cell_name, (x, y) in optimized_placement.items():
        pos = (x, y)
        slot_name = pos_to_slot.get(pos, f"UNKNOWN_at_{x}_{y}")
        optimized_map[cell_name] = {
            'x': x,
            'y': y,
            'cell_type': cell_types.get(cell_name, 'UNKNOWN'),
            'slot_name': slot_name
        }
    
    output_file = build_dir / f'{design_name}_simulated_annealing_placement.json'
    with open(output_file, 'w') as f:
        json.dump(optimized_map, f, indent=2)
    
    print(f"  Saved to: {output_file}")
    print()
    print("="*80)
    print("ULTRA-AGGRESSIVE SA Complete!")
    print("="*80)
    print()

if __name__ == '__main__':
    main()

