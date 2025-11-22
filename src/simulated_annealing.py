import random
import math
import sys
import os
import json
from pathlib import Path
from typing import Dict, List, Tuple, Set, Any, Optional

# Setup paths to import from parent directory
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, parent_dir)

# Import placer and design parser
import placer
from parse_design import build_nets_by_cell, parse_design

def schedule_temp(T, alpha): #alpha is the cooling rate
    return T * alpha

def wire_length(placement, nets_by_cell):
    """Calculate total Half-Perimeter Wire Length (HPWL) for all nets."""
    total_wl = 0
    all_nets = set()
    
    # Collect all unique nets
    for cell_nets in nets_by_cell.values():
        for net in cell_nets:
            all_nets.add(tuple(net))
    
    # Calculate HPWL for each net
    for net in all_nets:
        # Get positions of all cells in this net that are in placement
        xs = []
        ys = []
        for cell in net:
            if cell in placement:
                xs.append(placement[cell][0])
                ys.append(placement[cell][1])
        
        if xs and ys:  # Only if we have at least one cell
            hpwl = max(xs) - min(xs) + max(ys) - min(ys)
            total_wl += hpwl
    
    return total_wl

def delta_wire_length(placement, nets_by_cell, cell1, cell2):
    delta = 0

    # Convert nets to tuples to make them hashable
    affected_nets = set(tuple(net) for net in (nets_by_cell[cell1] + nets_by_cell[cell2]))

    for net in affected_nets:
        # Current HPWL
        xs = [placement[c][0] for c in net]
        ys = [placement[c][1] for c in net]
        hpwl_before = max(xs) - min(xs) + max(ys) - min(ys)

        # HPWL if swapped
        xs_swapped = []
        ys_swapped = []

        for c in net:
            if c == cell1:
                xs_swapped.append(placement[cell2][0])
                ys_swapped.append(placement[cell2][1])
            elif c == cell2:
                xs_swapped.append(placement[cell1][0])
                ys_swapped.append(placement[cell1][1])
            else:
                xs_swapped.append(placement[c][0])
                ys_swapped.append(placement[c][1])

        hpwl_after = max(xs_swapped) - min(xs_swapped) + max(ys_swapped) - min(ys_swapped)
        delta += (hpwl_after - hpwl_before)

    return delta



def swap_cells(placement, cell1, cell2): #swap function
    placement[cell1], placement[cell2] = placement[cell2], placement[cell1]



def simulated_annealing(placement, nets_by_cell, verbose=True):
    T = 100000
    T_final = 0.01
    alpha = 0.99  # Slower cooling for better results
    moves_per_temp = max(10, len(placement) // 10)  # More moves per temperature for better exploration
    cell_list = list(placement.keys())
    
    iteration = 0
    last_progress_update = 0
    progress_interval = 50  # Update progress every N iterations

    while T > T_final:
        iteration += 1
        for _ in range(moves_per_temp):
            cell1, cell2 = random.sample(cell_list, 2)
            wire_change = delta_wire_length(placement, nets_by_cell, cell1, cell2)

            if wire_change < 0:
                swap_cells(placement, cell1, cell2)
            else:
                # Accept with probability exp(-Δ/T)
                p = math.exp(-wire_change / T)
                if random.random() < p:
                    swap_cells(placement, cell1, cell2)

        T *= alpha
        
        # Show progress periodically (less frequent to avoid slowdown)
        if verbose and (iteration - last_progress_update >= progress_interval * 10 or T <= T_final):
            # Calculate progress based on temperature (log scale since we multiply by alpha)
            if T <= T_final:
                progress_pct = 100.0  # Done!
            else:
                temp_ratio = math.log(T / T_final) / math.log(100000 / T_final)
                progress_pct = (1.0 - temp_ratio) * 100
            print(f"  Iteration {iteration:4d} | Temperature: {T:8.2f} | Progress: {progress_pct:5.1f}%", end='\r')
            last_progress_update = iteration
    
    if verbose:
        print()  # New line after progress updates

    return placement


def export_placement(placement, output_file, design_name=None):
    """
    Export placement to JSON file.
    
    Args:
        placement: Dictionary {cell_name: (x, y)}
        output_file: Path to output JSON file
        design_name: Optional design name for metadata
    """
    # Convert placement format for export
    export_data = {
        "metadata": {
            "design": design_name or "unknown",
            "total_cells": len(placement),
            "format": "simulated_annealing_placement",
            "units": "micrometers"
        },
        "placement": {}
    }
    
    # Convert tuples to dicts for JSON serialization
    for cell_name, (x, y) in placement.items():
        export_data["placement"][cell_name] = {
            "x": x,
            "y": y
        }
    
    # Write to file
    output_file = Path(output_file)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_file, 'w') as f:
        json.dump(export_data, f, indent=2)
    
    return output_file


if __name__ == '__main__':
    # Run placer to generate placement
    design_name = 'arith'
    
    # Change to parent directory so placer can find fabric/ and designs/ folders
    original_cwd = os.getcwd()
    os.chdir(parent_dir)
    
    # Set sys.argv so placer.main() can read the design name
    original_argv = sys.argv
    sys.argv = ['placer.py', design_name]
    placer.main()  # This sets the global arith_map variable
    sys.argv = original_argv  # Restore original argv
    
    # Get the placement from placer
    placement_dict = placer.arith_map
    
    # Convert placement format from {cell_name: {'x': ..., 'y': ...}} to {cell_name: (x, y)}
    placement = {cell_name: (info['x'], info['y']) for cell_name, info in placement_dict.items()}
    
    # Parse design to get logical_db for building nets_by_cell
    # Note: We're still in parent_dir from the placer.main() call above
    design_file = Path('designs') / f'{design_name}_mapped.json'
    logical_db, netlist_graph = parse_design(design_file)
    
    # Build nets_by_cell structure
    nets_by_cell = build_nets_by_cell(logical_db)
    
    # Restore original working directory
    os.chdir(original_cwd)
    
    # Calculate initial wire length
    initial_wl = wire_length(placement, nets_by_cell)
    print(f"\n{'='*80}")
    print("SIMULATED ANNEALING OPTIMIZATION")
    print(f"{'='*80}")
    print(f"Design: {design_name}")
    print(f"Total cells: {len(placement)}")
    # Count unique nets
    all_nets = set()
    for cell_nets in nets_by_cell.values():
        for net in cell_nets:
            all_nets.add(tuple(net))
    print(f"Total nets: {len(all_nets)}")
    print(f"\nInitial wire length (HPWL): {initial_wl:,.2f} μm")
    print(f"\nRunning simulated annealing...")
    print("  (This may take a while depending on the design size)")
    
    # Run simulated annealing on the placement
    final_placement = simulated_annealing(placement, nets_by_cell)
    
    # Calculate final wire length
    final_wl = wire_length(final_placement, nets_by_cell)
    improvement = ((initial_wl - final_wl) / initial_wl) * 100 if initial_wl > 0 else 0
    
    # Print results
    print(f"\n{'='*80}")
    print("OPTIMIZATION RESULTS")
    print(f"{'='*80}")
    print(f"Initial wire length:  {initial_wl:>15,.2f} μm")
    print(f"Final wire length:    {final_wl:>15,.2f} μm")
    print(f"Improvement:          {improvement:>14.2f}%")
    print(f"Wire length saved:    {(initial_wl - final_wl):>15,.2f} μm")
    
    # Warn if result is worse
    if improvement < 0:
        print(f"\nWARNING: Optimization made placement worse!")
        print(f"   This can happen if:")
        print(f"   - Initial placement is already very good")
        print(f"   - Not enough iterations or moves per temperature")
        print(f"   - Temperature cools too quickly")
        print(f"   - Random swaps are disrupting good placement")
        print(f"   Consider:")
        print(f"   - Increasing moves_per_temp")
        print(f"   - Using slower cooling (higher alpha, e.g., 0.99)")
        print(f"   - Running multiple times and keeping best result")
    elif improvement > 0:
        print(f"\n Optimization successful! Wire length reduced by {abs(improvement):.2f}%")
    else:
        print(f"\nNo significant change in wire length")
    
    print(f"\nTotal cells placed: {len(final_placement)}")
    
    # Show placement statistics
    if final_placement:
        xs = [pos[0] for pos in final_placement.values()]
        ys = [pos[1] for pos in final_placement.values()]
        print(f"\nPlacement bounds:")
        print(f"  X: {min(xs):.2f} to {max(xs):.2f} μm (span: {max(xs) - min(xs):.2f} μm)")
        print(f"  Y: {min(ys):.2f} to {max(ys):.2f} μm (span: {max(ys) - min(ys):.2f} μm)")
    
    # Export placement to file
    output_dir = Path(parent_dir) / 'build' / design_name
    output_file = output_dir / f'{design_name}_simulated_annealing_placement.json'
    
    try:
        exported_path = export_placement(final_placement, output_file, design_name)
        print(f"\n{'='*80}")
        print("Optimization complete!")
        print(f"{'='*80}")
        print(f"\nPlacement exported to: {exported_path}")
        print(f"  File size: {exported_path.stat().st_size / 1024:.2f} KB")
    except Exception as e:
        print(f"\n{'='*80}")
        print("Optimization complete!")
        print(f"{'='*80}")
        print(f"\n Warning: Could not export placement to file: {e}")
        print("   Placement data is still available in the 'final_placement' variable.")
