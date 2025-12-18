#!/usr/bin/env python3
"""Compare HPWL before and after SA to see if it actually optimized"""

import json
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / 'src'))
sys.path.insert(0, str(Path(__file__).parent))

from parse_design import parse_design, build_nets_by_cell

def calculate_hpwl(placement, nets_by_cell):
    """Calculate total Half-Perimeter Wire Length"""
    total_hpwl = 0
    
    for cell_name, net_ids in nets_by_cell.items():
        if cell_name not in placement:
            continue
            
        cell_x, cell_y = placement[cell_name]
        
        for net_id in net_ids:
            # For each net, find all cells connected to it
            connected_cells = [c for c, nets in nets_by_cell.items() if net_id in nets]
            
            if len(connected_cells) < 2:
                continue
            
            # Get bounding box of all cells on this net
            xs = [placement[c][0] for c in connected_cells if c in placement]
            ys = [placement[c][1] for c in connected_cells if c in placement]
            
            if len(xs) < 2:
                continue
            
            # HPWL = (max_x - min_x) + (max_y - min_y)
            hpwl = (max(xs) - min(xs)) + (max(ys) - min(ys))
            total_hpwl += hpwl
    
    # Divide by 2 because each net is counted twice (once per connected cell)
    return total_hpwl / 2

def main():
    print("="*80)
    print("HPWL COMPARISON: Initial Placement vs SA Placement")
    print("="*80)
    
    # Load placements
    print("\n1. Loading placements...")
    with open('build/6502/6502_placement.map') as f:
        pm = json.load(f)
        initial_placement = {k: (v['x'], v['y']) for k, v in pm['placement'].items()}
    
    with open('build/6502/6502_simulated_annealing_placement.json') as f:
        sa_placement_data = json.load(f)
        sa_placement = {k: (v['x'], v['y']) for k, v in sa_placement_data.items()}
    
    print(f"   Initial placement: {len(initial_placement)} cells")
    print(f"   SA placement: {len(sa_placement)} cells")
    
    # Load netlist
    print("\n2. Loading netlist...")
    design_file = Path('designs/6502_mapped.json')
    logical_db, _ = parse_design(str(design_file))
    nets_by_cell = build_nets_by_cell(logical_db)
    print(f"   Loaded connectivity for {len(nets_by_cell)} cells")
    
    # Calculate HPWL
    print("\n3. Calculating HPWL...")
    initial_hpwl = calculate_hpwl(initial_placement, nets_by_cell)
    sa_hpwl = calculate_hpwl(sa_placement, nets_by_cell)
    
    print("\n" + "="*80)
    print("RESULTS:")
    print("="*80)
    print(f"Initial HPWL (greedy placer):  {initial_hpwl:,.2f} um")
    print(f"SA HPWL (after optimization):  {sa_hpwl:,.2f} um")
    print(f"Difference:                    {sa_hpwl - initial_hpwl:,.2f} um")
    print(f"Improvement:                   {100*(initial_hpwl - sa_hpwl)/initial_hpwl:,.2f}%")
    print("="*80)
    
    if abs(sa_hpwl - initial_hpwl) < 0.01:
        print("\n⚠️  SA made NO CHANGE to wire length!")
        print("   The placement is IDENTICAL to initial greedy placement.")
    elif sa_hpwl < initial_hpwl:
        print(f"\n✅ SA IMPROVED wire length by {100*(initial_hpwl - sa_hpwl)/initial_hpwl:.2f}%!")
    else:
        print(f"\n❌ SA made wire length WORSE by {100*(sa_hpwl - initial_hpwl)/initial_hpwl:.2f}%")

if __name__ == '__main__':
    main()

