#!/usr/bin/env python3
"""
Medium-temperature SA for 6502: Balance between exploration and optimization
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

def main():
    design_name = '6502'
    build_dir = Path('build') / design_name
    
    print("="*80)
    print(f"MEDIUM-Temperature Simulated Annealing for {design_name}")
    print("Strategy: Balanced exploration and optimization")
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
    
    # Parse design from MAPPED JSON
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
    fabric_data = load_yaml(fabric_file)
    fabric_cells_data = load_yaml(fabric_cells_file)
    slots_df_by_type = placer.load_fabric_slots_dataframe(fabric_cells_data, fabric_data)
    
    # Convert to dict format
    slots_by_type = {}
    for cell_type, df in slots_df_by_type.items():
        slots_by_type[cell_type] = df.to_dict('records')
    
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
    cell_types = {name: cell.cell_type for name, cell in logical_db.cells.items()}
    
    # Run MEDIUM SA
    print("\n" + "="*80)
    print("Step 4: Running MEDIUM-temperature simulated annealing...")
    print("="*80)
    print("  Strategy: Balanced temperature for good exploration + optimization")
    print()
    print("  Parameters:")
    print("    T_initial: 600,000 (3x higher than default)")
    print("    T_final: 0.01 (standard)")
    print("    alpha: 0.985 (balanced cooling)")
    print("    This will take 8-12 minutes...")
    print()
    
    # Convert to (x,y) format
    initial_placement = {name: (info['x'], info['y']) 
                        for name, info in placement_map.items()}
    
    # Calculate initial HPWL
    initial_hpwl = wire_length(initial_placement, nets_by_cell)
    print(f"  Initial HPWL: {initial_hpwl:,.2f} um ({initial_hpwl/1000:.2f} mm)")
    print()
    
    optimized_placement = simulated_annealing(
        placement=initial_placement,
        nets_by_cell=nets_by_cell,
        valid_types_by_position=valid_types_by_position,
        cell_types=cell_types,
        T_initial=600_000,  # Medium temp - 3x default
        T_final=0.01,
        alpha=0.985,  # Balanced cooling
        P_refine=0.7,
        P_explore=0.3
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
    print("MEDIUM-TEMPERATURE SA Complete!")
    print("="*80)
    print()
    if improvement > 0:
        print(f"SUCCESS! Reduced HPWL by {improvement:.2f}%")
    elif improvement < -1:
        print(f"WARNING: HPWL increased by {-improvement:.2f}%")
    else:
        print("Minimal change in HPWL")

if __name__ == '__main__':
    main()

