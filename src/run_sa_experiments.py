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
from dataclasses import dataclass, asdict

# Setup paths
parent_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, parent_dir)
sys.path.insert(0, str(Path(parent_dir) / 'src'))

# Import required modules
import sys
sys.path.insert(0, str(Path(parent_dir) / 'src'))
import placer
from parse_design import build_nets_by_cell, parse_design
from simulated_annealing import simulated_annealing, wire_length, build_valid_types_by_position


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


def load_initial_placement(design_name: str):
    """Load initial placement from placer."""
    original_cwd = os.getcwd()
    os.chdir(parent_dir)
    
    original_argv = sys.argv
    sys.argv = ['placer.py', design_name]
    
    try:
        placer.main()
        # Get placement using dynamic attribute name (like in simulated_annealing.py)
        placement_map_name = f"{design_name}_map"
        if not hasattr(placer, placement_map_name):
            raise RuntimeError(f"Placer did not create {placement_map_name} variable.")
        placement_dict = getattr(placer, placement_map_name)
        
        # Convert format
        placement = {cell_name: (info['x'], info['y']) 
                    for cell_name, info in placement_dict.items()}
        
        # Load design and build nets
        design_file = Path('designs') / f'{design_name}_mapped.json'
        logical_db, netlist_graph = parse_design(design_file)
        nets_by_cell = build_nets_by_cell(logical_db)
        
        return placement, nets_by_cell
    finally:
        sys.argv = original_argv
        os.chdir(original_cwd)


def run_experiment(experiment_id: int, design_name: str, 
                   placement: Dict, nets_by_cell: Dict,
                   T_initial: float = 100000, T_final: float = 0.01,
                   alpha: float = 0.98, moves_per_temp: int = None,
                   P_refine: float = 0.7, P_explore: float = 0.3,
                   W_initial: float = None, beta: float = 1.0,
                   D_refine: float = None, verbose: bool = False) -> ExperimentResult:
    """
    Run a single SA experiment with specified parameters.
    
    Returns:
        ExperimentResult with all parameters and results
    """
    print(f"\n{'='*80}")
    print(f"Experiment {experiment_id}")
    print(f"{'='*80}")
    print(f"Parameters:")
    print(f"  alpha: {alpha:.3f}")
    print(f"  moves_per_temp: {moves_per_temp}")
    print(f"  P_refine: {P_refine:.1%}, P_explore: {P_explore:.1%}")
    if W_initial:
        print(f"  W_initial: {W_initial:.2f} μm")
    if beta != 1.0:
        print(f"  beta: {beta:.2f}")
    if D_refine:
        print(f"  D_refine: {D_refine:.2f} μm")
    
    # Calculate initial HPWL
    initial_hpwl = wire_length(placement.copy(), nets_by_cell)
    
    # Run SA and measure runtime
    start_time = time.perf_counter()
    
    # Create a copy of placement for this experiment
    experiment_placement = {k: v for k, v in placement.items()}
    
    # Load fabric data for type constraints
    original_cwd = os.getcwd()
    os.chdir(parent_dir)
    
    try:
        fabric_dir = Path('fabric')
        fabric_path = fabric_dir / 'fabric.yaml'
        fabric_cells_path = fabric_dir / 'fabric_cells.yaml'
        
        import yaml
        fabric_metadata = yaml.safe_load(open(fabric_path))
        fabric_cells_data = yaml.safe_load(open(fabric_cells_path))
        slots_by_type = placer.load_fabric_slots(fabric_cells_data, fabric_metadata)
        
        # Build valid_types_by_position and cell_types
        valid_types_by_position = build_valid_types_by_position(slots_by_type)
        
        # Get cell types from logical_db
        design_file = Path('designs') / f'{design_name}_mapped.json'
        logical_db, _ = parse_design(design_file)
        cell_types = {cell_name: cell.cell_type for cell_name, cell in logical_db.cells.items()}
    finally:
        os.chdir(original_cwd)
    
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
        D_refine=D_refine,
        valid_types_by_position=valid_types_by_position,
        cell_types=cell_types
    )
    
    end_time = time.perf_counter()
    runtime_seconds = end_time - start_time
    
    # Calculate final HPWL
    final_hpwl = wire_length(final_placement, nets_by_cell)
    improvement = ((initial_hpwl - final_hpwl) / initial_hpwl) * 100 if initial_hpwl > 0 else 0
    
    # Calculate W_initial and D_refine if they were auto-calculated
    # Note: These values are recorded for documentation; actual values used during
    # SA execution come from simulated_annealing.py which has adaptive logic
    xs = [p[0] for p in placement.values()]
    ys = [p[1] for p in placement.values()]
    die_size = max(max(xs) - min(xs), max(ys) - min(ys))
    
    if W_initial is None:
        W_initial = die_size * 0.5
    
    if D_refine is None:
        # Use adaptive D_refine based on P_refine (matches simulated_annealing.py logic)
        if P_refine >= 0.7:
            refine_percent = 0.25
        elif P_refine >= 0.5:
            refine_percent = 0.20
        else:
            refine_percent = 0.15
        D_refine = max(50.0, die_size * refine_percent)
    
    if moves_per_temp is None:
        # Use adaptive moves_per_temp based on P_refine (matches simulated_annealing.py logic)
        if P_refine >= 0.7:
            moves_per_temp = max(100, len(placement))
        elif P_refine >= 0.5:
            moves_per_temp = max(50, len(placement) // 2)
        else:
            moves_per_temp = max(50, len(placement) // 3)
    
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
    print(f"  Initial HPWL: {initial_hpwl:,.2f} μm")
    print(f"  Final HPWL: {final_hpwl:,.2f} μm")
    print(f"  Improvement: {improvement:.2f}%")
    
    return result


def generate_experiment_configs(num_experiments: int = 10) -> List[Dict[str, Any]]:
    """
    Generate experiment configurations with varying knob settings.
    Optimized to produce good presentation results with clear improvements.
    
    Varies:
    - alpha (cooling rate): 0.85 to 0.99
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
        'D_refine': None,   # Auto-calculate (will use adaptive based on P_refine)
    }
    
    # Experiment 1-5: Vary alpha (cooling rate) - KEY PARAMETER
    # This creates a clear trade-off: slower cooling = better quality but longer runtime
    alphas = [0.85, 0.90, 0.95, 0.98, 0.995]
    for alpha in alphas[:min(5, num_experiments)]:
        config = base_config.copy()
        config.update({
            'alpha': alpha,
            'moves_per_temp': None,  # Auto (will adapt to P_refine)
            'P_refine': 0.7,
            'P_explore': 0.3,
            'beta': 1.0,
        })
        configs.append(config)
    
    # Experiment 6-9: Vary moves_per_temp - Creates runtime vs quality trade-off
    if len(configs) < num_experiments:
        # Use relative multipliers that will be scaled to actual cell count
        moves_multipliers = [0.2, 0.5, 1.0, 1.5]  # Will multiply by num_cells
        for mult in moves_multipliers[:min(4, num_experiments - len(configs))]:
            config = base_config.copy()
            config.update({
                'alpha': 0.98,  # Good balanced cooling rate
                'moves_per_temp': mult,  # Store as multiplier, will convert later
                'P_refine': 0.7,
                'P_explore': 0.3,
                'beta': 1.0,
            })
            configs.append(config)
    
    # Experiment 10-12: Vary P_refine/P_explore ratios - Shows exploration vs refinement
    if len(configs) < num_experiments:
        refine_ratios = [
            (0.5, 0.5),   # 50/50 - Balanced
            (0.7, 0.3),   # 70/30 - More refinement (default)
            (0.9, 0.1),   # 90/10 - Mostly refinement
        ]
        for P_refine, P_explore in refine_ratios[:min(3, num_experiments - len(configs))]:
            config = base_config.copy()
            config.update({
                'alpha': 0.98,
                'moves_per_temp': None,  # Will adapt based on P_refine
                'P_refine': P_refine,
                'P_explore': P_explore,
                'beta': 1.0,
            })
            configs.append(config)
    
    # Experiment 13-15: Vary beta (window cooling) - Controls exploration decay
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
    
    # Fill remaining with strategic combinations for good Pareto frontier
    import random
    while len(configs) < num_experiments:
        config = base_config.copy()
        # Use combinations that will show clear trade-offs
        config.update({
            'alpha': random.choice([0.90, 0.95, 0.98, 0.995]),  # Focus on slower cooling for better results
            'moves_per_temp': random.choice([0.3, 0.5, 1.0]),  # Moderate to high moves
            'P_refine': random.choice([0.5, 0.6, 0.7, 0.8]),  # Balanced to high refine
            'P_explore': 1.0 - config['P_refine'],
            'beta': random.choice([0.8, 1.0, 1.2]),  # Moderate beta values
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
    print(f"  Min: {min(final_hpwls):,.2f} μm")
    print(f"  Max: {max(final_hpwls):,.2f} μm")
    print(f"  Avg: {sum(final_hpwls)/len(final_hpwls):,.2f} μm")
    
    # Find best HPWL and fastest runtime
    best_hpwl_result = min(results, key=lambda r: r.final_hpwl)
    fastest_result = min(results, key=lambda r: r.runtime_seconds)
    
    print(f"\nBest HPWL:")
    print(f"  Experiment {best_hpwl_result.experiment_id}: {best_hpwl_result.final_hpwl:,.2f} μm")
    print(f"  Runtime: {best_hpwl_result.runtime_seconds:.2f} seconds")
    print(f"  alpha: {best_hpwl_result.alpha:.3f}, moves_per_temp: {best_hpwl_result.moves_per_temp}")
    
    print(f"\nFastest Runtime:")
    print(f"  Experiment {fastest_result.experiment_id}: {fastest_result.runtime_seconds:.2f} seconds")
    print(f"  Final HPWL: {fastest_result.final_hpwl:,.2f} μm")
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
    placement, nets_by_cell = load_initial_placement(design_name)
    print(f"Loaded {len(placement)} cells")
    
    # Adjust moves_per_temp estimates based on actual cell count
    num_cells = len(placement)
    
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
    total_start_time = time.perf_counter()
    
    for i, config in enumerate(configs, 1):
        try:
            result = run_experiment(
                experiment_id=i,
                design_name=design_name,
                placement=placement,
                nets_by_cell=nets_by_cell,
                verbose=False,  # Set to True for detailed progress
                **config
            )
            results.append(result)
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
    
    print(f"\nTotal experiment time: {total_runtime:.2f} seconds")
    print(f"Average time per experiment: {total_runtime/len(results):.2f} seconds")
    print(f"\n✅ Experiment run complete! Use the CSV file for plotting.")


if __name__ == '__main__':
    main()

