#!/usr/bin/env python3
"""
SA Placer Knob Exploration - Experiment Runner

Runs multiple simulated annealing experiments with different knob settings
to explore the trade-off between runtime and solution quality (HPWL).

This script:
1. Runs 5-10+ experiments with varying parameters
2. Tracks runtime for each experiment
3. Collects (Runtime, Final HPWL) pairs
4. Saves results to CSV/JSON for plotting

Usage:
    python run_sa_experiments.py <design_name> [--num-experiments N]
    
Example:
    python run_sa_experiments.py 6502 --num-experiments 10
"""

import sys
import os
import time
import json
import csv
from pathlib import Path
from typing import Dict, List, Tuple, Any
import copy
from dataclasses import dataclass, asdict

# Setup paths
parent_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, parent_dir)
sys.path.insert(0, str(Path(parent_dir) / 'src'))

# Import required modules
import placer
from parse_design import build_nets_by_cell, parse_design
from src.simulated_annealing import simulated_annealing, wire_length


@dataclass
class ExperimentResult:
    """Stores results from a single SA experiment."""
    experiment_id: int
    design_name: str
    
    # Parameters
    T_initial: float
    T_final: float
    alpha: float
    moves_per_temp: int
    P_refine: float
    P_explore: float
    W_initial: float
    beta: float
    D_refine: float
    
    # Results
    runtime_seconds: float
    initial_hpwl: float
    final_hpwl: float
    improvement_percent: float
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON/CSV export."""
        return asdict(self)


def export_placement_map(placement_dict, output_file, design_name=None):
    """
    Export placement to .map file format in JSON.
    Format: JSON with design_name, total_cells, and placement dictionary
    
    Args:
        placement_dict: Dictionary {cell_name: {slot_name, x, y, cell_type}}
        output_file: Path to output .map file
        design_name: Optional design name
    """
    output_file = Path(output_file)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    
    # Build JSON structure
    output_data = {
        "design_name": design_name if design_name else "unknown",
        "total_cells": len(placement_dict),
        "placement": {}
    }
    
    # Copy placement data (already in correct format)
    for cell_name, place_info in placement_dict.items():
        output_data["placement"][cell_name] = {
            "slot_name": place_info['slot_name'],
            "x": place_info['x'],
            "y": place_info['y'],
            "cell_type": place_info['cell_type']
        }
    
    # Write JSON file with indentation for readability
    with open(output_file, 'w') as f:
        json.dump(output_data, f, indent=2)
    
    return output_file


def load_initial_placement(design_name: str):
    """
    Load initial placement from placer.
    
    Returns:
        tuple: (placement_dict_full, placement_dict_simple, nets_by_cell)
        - placement_dict_full: {cell_name: {slot_name, x, y, cell_type}} - for .map export
        - placement_dict_simple: {cell_name: (x, y)} - for SA optimization
        - nets_by_cell: Dictionary mapping cells to their nets
    """
    original_cwd = os.getcwd()
    os.chdir(parent_dir)
    
    original_argv = sys.argv
    sys.argv = ['placer.py', design_name]
    
    try:
        # Get full placement dict from placer (contains slot_name, x, y, cell_type)
        placement_dict_full = placer.main()
        
        if placement_dict_full is None:
            raise RuntimeError(f"Placer failed to generate placement for {design_name}")
        
        # Create simplified format for SA (just x, y tuples)
        placement_dict_simple = {cell_name: (info['x'], info['y']) 
                                 for cell_name, info in placement_dict_full.items()}
        
        # Load design and build nets
        design_file = Path('designs') / f'{design_name}_mapped.json'
        logical_db, netlist_graph = parse_design(design_file)
        nets_by_cell = build_nets_by_cell(logical_db)
        
        return placement_dict_full, placement_dict_simple, nets_by_cell
    finally:
        sys.argv = original_argv
        os.chdir(original_cwd)


def run_experiment(experiment_id: int, design_name: str, 
                   placement: Dict, nets_by_cell: Dict,
                   T_initial: float = 100000, T_final: float = 0.01,
                   alpha: float = 0.98, moves_per_temp: int = None,
                   P_refine: float = 0.7, P_explore: float = 0.3,
                   W_initial: float = None, beta: float = 1.0,
                   D_refine: float = None, verbose: bool = False) -> Tuple[ExperimentResult, Dict]:
    """
    Run a single SA experiment with specified parameters.
    
    Returns:
        Tuple of (ExperimentResult, final_placement_dict)
        - ExperimentResult: All parameters and results
        - final_placement_dict: Final placement {cell_name: (x, y)} after SA
    """
    print(f"\n{'='*80}")
    print(f"Experiment {experiment_id}")
    print(f"{'='*80}")
    print(f"Parameters:")
    print(f"  alpha: {alpha:.3f}")
    print(f"  moves_per_temp: {moves_per_temp}")
    print(f"  P_refine: {P_refine:.1%}, P_explore: {P_explore:.1%}")
    if W_initial:
        print(f"  W_initial: {W_initial:.2f} um")
    if beta != 1.0:
        print(f"  beta: {beta:.2f}")
    if D_refine:
        print(f"  D_refine: {D_refine:.2f} um")
    
    # Calculate initial HPWL
    initial_hpwl = wire_length(placement.copy(), nets_by_cell)
    
    # Run SA and measure runtime
    start_time = time.perf_counter()
    
    # Create a deep copy of placement for this experiment
    # Note: simulated_annealing modifies placement in place
    experiment_placement = copy.deepcopy(placement)
    
    # Call simulated_annealing with all parameters
    final_placement = simulated_annealing(
        experiment_placement, nets_by_cell,
        verbose=verbose,
        T_initial=T_initial,
        T_final=T_final,
        alpha=alpha,
        moves_per_temp=moves_per_temp,
        P_refine=P_refine,
        P_explore=P_explore,
        W_initial=W_initial,
        beta=beta,
        D_refine=D_refine
    )
    
    end_time = time.perf_counter()
    runtime_seconds = end_time - start_time
    
    # Calculate final HPWL
    final_hpwl = wire_length(final_placement, nets_by_cell)
    improvement = ((initial_hpwl - final_hpwl) / initial_hpwl) * 100 if initial_hpwl > 0 else 0
    
    # Calculate W_initial and D_refine if they were auto-calculated
    if W_initial is None:
        xs = [p[0] for p in placement.values()]
        ys = [p[1] for p in placement.values()]
        die_size = max(max(xs) - min(xs), max(ys) - min(ys))
        W_initial = die_size * 0.5
    
    if D_refine is None:
        xs = [p[0] for p in placement.values()]
        ys = [p[1] for p in placement.values()]
        die_size = max(max(xs) - min(xs), max(ys) - min(ys))
        D_refine = max(50.0, die_size * 0.05)
    
    if moves_per_temp is None:
        moves_per_temp = max(10, len(placement) // 5)
    
    result = ExperimentResult(
        experiment_id=experiment_id,
        design_name=design_name,
        T_initial=T_initial,
        T_final=T_final,
        alpha=alpha,
        moves_per_temp=moves_per_temp,
        P_refine=P_refine,
        P_explore=P_explore,
        W_initial=W_initial,
        beta=beta,
        D_refine=D_refine,
        runtime_seconds=runtime_seconds,
        initial_hpwl=initial_hpwl,
        final_hpwl=final_hpwl,
        improvement_percent=improvement
    )
    
    print(f"\nResults:")
    print(f"  Runtime: {runtime_seconds:.2f} seconds")
    print(f"  Initial HPWL: {initial_hpwl:,.2f} um")
    print(f"  Final HPWL: {final_hpwl:,.2f} um")
    print(f"  Improvement: {improvement:.2f}%")
    
    return result, final_placement


def generate_experiment_configs(num_experiments: int = 10) -> List[Dict[str, Any]]:
    """
    Generate experiment configurations with varying knob settings.
    
    Varies:
    - alpha (cooling rate): 0.80 to 0.99
    - moves_per_temp: different values
    - P_refine/P_explore: different ratios
    - beta: different window cooling rates
    """
    configs = []
    
    # Base configuration
    base_config = {
        'T_initial': 100000,
        'T_final': 0.01,
        'W_initial': None,  # Auto-calculate
        'D_refine': None,   # Auto-calculate
    }
    
    # Experiment 1-3: Vary alpha (cooling rate)
    alphas = [0.85, 0.90, 0.95, 0.98, 0.99]
    for i, alpha in enumerate(alphas[:min(5, num_experiments)]):
        config = base_config.copy()
        config.update({
            'alpha': alpha,
            'moves_per_temp': None,  # Auto
            'P_refine': 0.7,
            'P_explore': 0.3,
            'beta': 1.0,
        })
        configs.append(config)
    
    # Experiment 4-6: Vary moves_per_temp (will be scaled per design)
    if len(configs) < num_experiments:
        # Use relative multipliers that will be scaled to actual cell count
        moves_multipliers = [0.1, 0.2, 0.3, 0.5]  # Will multiply by num_cells
        for mult in moves_multipliers[:min(4, num_experiments - len(configs))]:
            config = base_config.copy()
            config.update({
                'alpha': 0.98,
                'moves_per_temp': mult,  # Store as multiplier, will convert later
                'P_refine': 0.7,
                'P_explore': 0.3,
                'beta': 1.0,
            })
            configs.append(config)
    
    # Experiment 7-8: Vary P_refine/P_explore ratios
    if len(configs) < num_experiments:
        refine_ratios = [
            (0.5, 0.5),  # 50/50
            (0.8, 0.2),  # 80/20
            (0.9, 0.1),  # 90/10
        ]
        for P_refine, P_explore in refine_ratios[:min(3, num_experiments - len(configs))]:
            config = base_config.copy()
            config.update({
                'alpha': 0.98,
                'moves_per_temp': None,
                'P_refine': P_refine,
                'P_explore': P_explore,
                'beta': 1.0,
            })
            configs.append(config)
    
    # Experiment 9-10: Vary beta (window cooling)
    if len(configs) < num_experiments:
        betas = [0.5, 1.0, 1.5, 2.0]
        for beta in betas[:min(4, num_experiments - len(configs))]:
            config = base_config.copy()
            config.update({
                'alpha': 0.98,
                'moves_per_temp': None,
                'P_refine': 0.7,
                'P_explore': 0.3,
                'beta': beta,
            })
            configs.append(config)
    
    # Fill remaining with random variations
    import random
    while len(configs) < num_experiments:
        config = base_config.copy()
        p_refine = random.choice([0.5, 0.6, 0.7, 0.8, 0.9])
        config.update({
            'alpha': random.choice([0.85, 0.90, 0.95, 0.98, 0.99]),
            'moves_per_temp': None,
            'P_refine': p_refine,
            'P_explore': 1.0 - p_refine,
            'beta': random.choice([0.5, 1.0, 1.5, 2.0]),
        })
        configs.append(config)
    
    return configs[:num_experiments]


def save_results(results: List[ExperimentResult], design_name: str, output_dir: Path):
    """Save experiment results to CSV and JSON files."""
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Save as JSON
    json_file = output_dir / f'{design_name}_sa_experiments.json'
    with open(json_file, 'w') as f:
        json.dump([r.to_dict() for r in results], f, indent=2)
    
    # Save as CSV (for easy plotting)
    csv_file = output_dir / f'{design_name}_sa_experiments.csv'
    with open(csv_file, 'w', newline='') as f:
        if results:
            writer = csv.DictWriter(f, fieldnames=results[0].to_dict().keys())
            writer.writeheader()
            for result in results:
                writer.writerow(result.to_dict())
    
    print(f"\n{'='*80}")
    print(f"Results saved:")
    print(f"  JSON: {json_file}")
    print(f"  CSV:  {csv_file}")
    print(f"{'='*80}")
    
    return json_file, csv_file


def print_summary(results: List[ExperimentResult]):
    """Print summary statistics."""
    if not results:
        return
    
    print(f"\n{'='*80}")
    print("EXPERIMENT SUMMARY")
    print(f"{'='*80}")
    
    runtimes = [r.runtime_seconds for r in results]
    final_hpwls = [r.final_hpwl for r in results]
    
    print(f"\nRuntime Statistics:")
    print(f"  Min: {min(runtimes):.2f} seconds")
    print(f"  Max: {max(runtimes):.2f} seconds")
    print(f"  Avg: {sum(runtimes)/len(runtimes):.2f} seconds")
    
    print(f"\nFinal HPWL Statistics:")
    print(f"  Min: {min(final_hpwls):,.2f} um")
    print(f"  Max: {max(final_hpwls):,.2f} um")
    print(f"  Avg: {sum(final_hpwls)/len(final_hpwls):,.2f} um")
    
    # Find best HPWL and fastest runtime
    best_hpwl_result = min(results, key=lambda r: r.final_hpwl)
    fastest_result = min(results, key=lambda r: r.runtime_seconds)
    
    print(f"\nBest HPWL:")
    print(f"  Experiment {best_hpwl_result.experiment_id}: {best_hpwl_result.final_hpwl:,.2f} um")
    print(f"  Runtime: {best_hpwl_result.runtime_seconds:.2f} seconds")
    print(f"  alpha: {best_hpwl_result.alpha:.3f}, moves_per_temp: {best_hpwl_result.moves_per_temp}")
    
    print(f"\nFastest Runtime:")
    print(f"  Experiment {fastest_result.experiment_id}: {fastest_result.runtime_seconds:.2f} seconds")
    print(f"  Final HPWL: {fastest_result.final_hpwl:,.2f} um")
    print(f"  alpha: {fastest_result.alpha:.3f}, moves_per_temp: {fastest_result.moves_per_temp}")


def main():
    if len(sys.argv) < 2:
        print("Usage: python run_sa_experiments.py <design_name> [--num-experiments N]")
        print("Example: python run_sa_experiments.py 6502 --num-experiments 10")
        sys.exit(1)
    
    design_name = sys.argv[1]
    num_experiments = 10
    
    # Parse optional arguments
    if '--num-experiments' in sys.argv:
        idx = sys.argv.index('--num-experiments')
        if idx + 1 < len(sys.argv):
            num_experiments = int(sys.argv[idx + 1])
    
    print(f"{'='*80}")
    print(f"SA PLACER KNOB EXPLORATION")
    print(f"{'='*80}")
    print(f"Design: {design_name}")
    print(f"Number of experiments: {num_experiments}")
    print(f"{'='*80}")
    
    # Load initial placement
    print("\nLoading initial placement...")
    placement_full, placement_simple, nets_by_cell = load_initial_placement(design_name)
    print(f"Loaded {len(placement_simple)} cells")
    
    # We'll use placement_simple for SA (faster), but keep placement_full for .map export
    
    # Adjust moves_per_temp estimates based on actual cell count
    num_cells = len(placement_simple)
    
    # Generate experiment configurations
    configs = generate_experiment_configs(num_experiments)
    
    # Adjust moves_per_temp in configs that specify it
    for config in configs:
        if config.get('moves_per_temp') is not None:
            moves_val = config['moves_per_temp']
            if isinstance(moves_val, (int, float)) and moves_val < 1.0:
                # It's a multiplier, convert to actual value
                config['moves_per_temp'] = max(10, int(moves_val * num_cells))
            elif isinstance(moves_val, float) and moves_val >= 1.0:
                # Already an actual value, just ensure it's an int
                config['moves_per_temp'] = max(10, int(moves_val))
    
    # Run experiments
    results = []
    best_hpwl = float('inf')
    best_placement_simple = None
    best_experiment_id = None
    total_start_time = time.perf_counter()
    
    for i, config in enumerate(configs, 1):
        try:
            result, final_placement_simple = run_experiment(
                experiment_id=i,
                design_name=design_name,
                placement=placement_simple,
                nets_by_cell=nets_by_cell,
                verbose=False,  # Set to True for detailed progress
                **config
            )
            results.append(result)
            
            # Track best placement (lowest HPWL)
            if result.final_hpwl < best_hpwl:
                best_hpwl = result.final_hpwl
                best_placement_simple = final_placement_simple
                best_experiment_id = i
                print(f"  [BEST] New best HPWL: {best_hpwl:,.2f} um (Experiment {i})")
        except Exception as e:
            print(f"\nERROR in experiment {i}: {e}")
            import traceback
            traceback.print_exc()
            continue
    
    total_end_time = time.perf_counter()
    total_runtime = total_end_time - total_start_time
    
    # Print summary
    print_summary(results)
    
    # Save results
    output_dir = Path(parent_dir) / 'build' / design_name
    json_file, csv_file = save_results(results, design_name, output_dir)
    
    # Save best placement as .map file
    if best_placement_simple is not None:
        print(f"\n{'='*80}")
        print("SAVING BEST PLACEMENT")
        print(f"{'='*80}")
        print(f"Best HPWL: {best_hpwl:,.2f} um (from Experiment {best_experiment_id})")
        
        # Convert best placement back to full format for .map export
        # Since SA swaps cells, we need to map final positions back to slots
        # Strategy: Create a mapping from (x, y) positions to slots from original placement
        # Then assign slots based on where each cell ended up
        
        # Build position-to-slot mapping from original placement
        position_to_slot = {}
        for cell_name, info in placement_full.items():
            pos_key = (info['x'], info['y'])
            if pos_key not in position_to_slot:
                position_to_slot[pos_key] = {
                    'slot_name': info['slot_name'],
                    'cell_type': info['cell_type']
                }
        
        # Reconstruct full format: assign slots based on final positions
        best_placement_full = {}
        for cell_name, (x, y) in best_placement_simple.items():
            pos_key = (x, y)
            if pos_key in position_to_slot:
                slot_info = position_to_slot[pos_key]
                best_placement_full[cell_name] = {
                    'slot_name': slot_info['slot_name'],
                    'x': x,
                    'y': y,
                    'cell_type': slot_info['cell_type']
                }
            else:
                # Fallback: use original cell info if position not found
                original_info = placement_full.get(cell_name, {})
                best_placement_full[cell_name] = {
                    'slot_name': original_info.get('slot_name', f'unknown_{cell_name}'),
                    'x': x,
                    'y': y,
                    'cell_type': original_info.get('cell_type', 'unknown')
                }
        
        # Save as .map file
        map_file = output_dir / f'{design_name}.map'
        export_placement_map(best_placement_full, map_file, design_name)
        print(f"Best placement saved to: {map_file}")
        
        # Print Final Total HPWL (REQUIRED OUTPUT)
        print(f"\n{'='*80}")
        print("FINAL TOTAL HPWL")
        print(f"{'='*80}")
        print(f"Final Total HPWL: {best_hpwl:,.2f} um")
        print(f"{'='*80}")
    else:
        print(f"\nWARNING: No valid placement found to save!")
    
    print(f"\nTotal experiment time: {total_runtime:.2f} seconds")
    print(f"Average time per experiment: {total_runtime/len(results):.2f} seconds")
    print(f"\n[SUCCESS] Experiment run complete! Use the CSV file for plotting.")


if __name__ == '__main__':
    main()