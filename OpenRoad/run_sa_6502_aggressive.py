#!/usr/bin/env python3
"""
Aggressive SA tuning for 6502 to reduce routing congestion
"""

import sys
import json
from pathlib import Path

# Add directories to path
parent_dir = Path(__file__).parent
sys.path.insert(0, str(parent_dir))
sys.path.insert(0, str(parent_dir / 'src'))

from simulated_annealing import simulated_annealing, normalize_nets_to_tuples, wire_length
import placer
from placer import load_fabric_slots_dataframe
from parse_design import parse_design, build_nets_by_cell

def load_yaml(file_path):
    import yaml
    with open(file_path, 'r') as f:
        return yaml.safe_load(f)

def build_valid_types_by_position(slots_by_type):
    """Build mapping from position to valid cell types"""
    valid_types = {}
    for cell_type, slots_list in slots_by_type.items():
        for slot in slots_list:
            pos = (slot['x'], slot['y'])
            if pos not in valid_types:
                valid_types[pos] = set()
            valid_types[pos].add(cell_type)
    return valid_types

def main():
    design_name = '6502'
    build_dir = Path('build') / design_name
    
    print("="*80)
    print(f"AGGRESSIVE Simulated Annealing for {design_name}")
    print("Goal: Reduce routing congestion")
    print("="*80)
    
    # Step 1: Run initial placement
    print("\nStep 1: Running placer to get initial placement...")
    sys.argv = ['placer.py', design_name]
    placer.main()
    
    placement_file = build_dir / f'{design_name}_placement.map'
    
    # Parse the JSON placement map
    with open(placement_file, 'r') as f:
        placement_data = json.load(f)
    
    placement_map = placement_data['placement']
    print(f"  Loaded {len(placement_map)} placed cells")
    
    # Convert to (x, y) tuples for SA
    placement = {cell_name: (info['x'], info['y']) for cell_name, info in placement_map.items()}
    
    # Step 2: Parse design
    print("Step 2: Parsing design netlist...")
    design_file = parent_dir / 'designs' / f'{design_name}_mapped.json'
    logical_db, netlist_graph = parse_design(design_file)
    nets_by_cell = build_nets_by_cell(logical_db)
    # CRITICAL: Normalize nets to tuples for SA performance!
    nets_by_cell = normalize_nets_to_tuples(nets_by_cell)
    print(f"  Built connectivity for {len(nets_by_cell)} cells")
    cell_types = {cell_name: cell.cell_type for cell_name, cell in logical_db.cells.items()}
    
    # Step 3: Load fabric
    print("Step 3: Loading fabric constraints...")
    fabric_file = parent_dir / 'fabric' / 'fabric.yaml'
    fabric_cells_file = parent_dir / 'fabric' / 'fabric_cells.yaml'
    fabric_data = load_yaml(fabric_file)
    fabric_cells_data = load_yaml(fabric_cells_file)
    slots_df_by_type = placer.load_fabric_slots_dataframe(fabric_cells_data, fabric_data)
    slots_by_type = {}
    for cell_type, df in slots_df_by_type.items():
        slots_by_type[cell_type] = df.to_dict('records')
    valid_types_by_position = build_valid_types_by_position(slots_by_type)
    print(f"  Loaded {len(valid_types_by_position)} slot positions")
    
    # Step 4: OPTIMIZED SA with T=500k (sweet spot!)
    print("\nStep 4: Running OPTIMIZED simulated annealing...")
    print("  Strategy: T=500k for spreading cells + reducing congestion")
    print()
    print("  Parameters:")
    print("    T_initial: 500,000 (sweet spot temp!)")
    print("    T_final: 0.001 (fine optimization)")
    print("    alpha: 0.99 (slower cooling = more iterations)")
    print("    This will take 8-12 minutes...")
    print()
    
    # Calculate initial HPWL
    initial_hpwl = wire_length(placement, nets_by_cell)
    print(f"  Initial HPWL: {initial_hpwl:,.2f} um ({initial_hpwl/1000:.2f} mm)")
    print()
    
    optimized_placement = simulated_annealing(
        placement=placement,
        nets_by_cell=nets_by_cell,
        verbose=True,
        T_initial=500000,  # Sweet spot temp for spreading!
        T_final=0.001,     # Lower final = finer optimization
        alpha=0.99,        # Slower cooling = more iterations
        moves_per_temp=None,
        valid_types_by_position=valid_types_by_position,
        cell_types=cell_types
    )
    
    # Calculate final HPWL
    final_hpwl = wire_length(optimized_placement, nets_by_cell)
    improvement = 100 * (initial_hpwl - final_hpwl) / initial_hpwl
    
    print()
    print("="*80)
    print("SA Optimization Results:")
    print("="*80)
    print(f"  Initial HPWL: {initial_hpwl:>15,.2f} um  ({initial_hpwl/1000:>7.2f} mm)")
    print(f"  Final HPWL:   {final_hpwl:>15,.2f} um  ({final_hpwl/1000:>7.2f} mm)")
    print(f"  Improvement:  {improvement:>14.2f}%")
    print(f"  Wire saved:   {initial_hpwl - final_hpwl:>15,.2f} um")
    print("="*80)
    print()
    
    # Step 5: Save
    print("\nStep 5: Saving optimized placement...")
    output_file = build_dir / f'{design_name}_simulated_annealing_placement.json'
    
    # Build position to slot mapping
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
    
    with open(output_file, 'w') as f:
        json.dump(optimized_map, f, indent=2)
    
    print(f"  Saved to: {output_file}")
    print()
    print("="*80)
    print("AGGRESSIVE SA Complete!")
    print("="*80)
    print()
    print("Next: Run full flow to test routing")
    print()

if __name__ == '__main__':
    main()

