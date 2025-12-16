#!/usr/bin/env python3
"""
Run simulated annealing optimization on z80 placement with 100M temperature
"""
import sys
import os
import json
from pathlib import Path

# Setup paths
parent_dir = Path(__file__).parent.absolute()
sys.path.insert(0, str(parent_dir))
sys.path.insert(0, str(parent_dir / 'src'))

# Import required modules
from src.simulated_annealing import simulated_annealing, build_valid_types_by_position
from parse_design import build_nets_by_cell, parse_design
import placer
import yaml

def load_yaml(file_path: Path):
    """Load a YAML file"""
    with open(file_path, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)

def main():
    design_name = 'z80'
    print(f"\n{'='*80}")
    print(f"Simulated Annealing Optimization for {design_name}")
    print(f"{'='*80}\n")
    
    # Change to project directory
    os.chdir(parent_dir)
    
    # Step 1: Run placer to get initial placement
    print("Step 1: Running placer to get initial placement...")
    original_argv = sys.argv
    sys.argv = ['placer.py', design_name]
    placer.main()
    sys.argv = original_argv
    
    # Step 2: Get placement map
    print("Step 2: Loading placement map...")
    build_dir = parent_dir / 'build' / design_name
    placement_file = build_dir / f'{design_name}_placement.map'
    
    if not placement_file.exists():
        print(f"Error: Placement file not found: {placement_file}")
        sys.exit(1)
    
    # Parse the JSON placement map
    with open(placement_file, 'r') as f:
        placement_data = json.load(f)
    
    placement_map = placement_data['placement']
    print(f"  Loaded {len(placement_map)} placed cells")
    
    # Convert to (x, y) tuples for SA
    placement = {cell_name: (info['x'], info['y']) for cell_name, info in placement_map.items()}
    
    # Step 3: Parse design to get nets
    print("Step 3: Parsing design netlist...")
    design_file = parent_dir / 'designs' / f'{design_name}_mapped.json'
    logical_db, netlist_graph = parse_design(design_file)
    
    # Build nets_by_cell structure
    nets_by_cell = build_nets_by_cell(logical_db)
    print(f"  Built connectivity for {len(nets_by_cell)} cells")
    
    # Build cell_types mapping
    cell_types = {cell_name: cell.cell_type for cell_name, cell in logical_db.cells.items()}
    
    # Step 4: Load fabric info for type constraints
    print("Step 4: Loading fabric constraints...")
    fabric_file = parent_dir / 'fabric' / 'fabric.yaml'
    fabric_cells_file = parent_dir / 'fabric' / 'fabric_cells.yaml'
    
    fabric_data = load_yaml(fabric_file)
    fabric_cells_data = load_yaml(fabric_cells_file)
    
    # Load slots by type using placer function
    slots_df_by_type = placer.load_fabric_slots_dataframe(fabric_cells_data, fabric_data)
    
    # Convert DataFrames to list of dicts for SA
    slots_by_type = {}
    for cell_type, df in slots_df_by_type.items():
        slots_by_type[cell_type] = df.to_dict('records')
    
    valid_types_by_position = build_valid_types_by_position(slots_by_type)
    print(f"  Loaded {len(valid_types_by_position)} slot positions with type constraints")
    
    # Step 5: Run simulated annealing with 100M temperature
    print("\nStep 5: Running simulated annealing optimization...")
    print("  This will take a VERY long time (100M temperature, very slow cooling)...")
    print(f"  Initial temperature: 100000000 (100M)")
    print(f"  Final temperature: 0.01")
    print(f"  Cooling rate: 0.9999 (very slow)")
    print()
    
    optimized_placement = simulated_annealing(
        placement=placement,
        nets_by_cell=nets_by_cell,
        verbose=True,
        T_initial=100000000,  # 100 million
        T_final=0.01,
        alpha=0.9999,  # very slow cooling
        moves_per_temp=None,  # Auto-calculate
        valid_types_by_position=valid_types_by_position,
        cell_types=cell_types
    )
    
    # Step 6: Save optimized placement
    print("\nStep 6: Saving optimized placement...")
    output_file = build_dir / f'{design_name}_simulated_annealing_placement.json'
    
    # Build reverse mapping: (x, y) -> slot_name from fabric data
    pos_to_slot = {}
    for cell_type, slots_list in slots_by_type.items():
        for slot in slots_list:
            pos = (slot['x'], slot['y'])
            pos_to_slot[pos] = slot['name']
    
    # Convert back to dict format with all info including slot_name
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
    
    print(f"  Saved optimized placement to: {output_file}")
    
    print(f"\n{'='*80}")
    print(f"Simulated Annealing Complete!")
    print(f"{'='*80}\n")
    print("Next steps:")
    print(f"  1. Re-run ECO generator: python src/eco_generator.py {design_name}")
    print(f"  2. Re-run rename: python rename.py {design_name}")
    print(f"  3. Re-run make_def: python make_def.py {design_name}")
    print(f"  4. Re-run add_nets: python add_nets_to_def.py {design_name} <output_def>")
    print(f"  5. Re-run routing in Docker")
    print()

if __name__ == '__main__':
    main()


