#!/usr/bin/env python3
"""
SA Placer Knob Exploration - Plotting Script

Creates a 2D scatter plot showing Runtime vs Final HPWL from SA experiments.
This visualizes the Pareto frontier and helps identify optimal knob settings.

Usage:
    python plot_sa_experiments.py <design_name>
    
Example:
    python plot_sa_experiments.py 6502
"""

import sys
import os
import json
import csv
from pathlib import Path
from typing import List, Dict, Any, Tuple
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np

# Setup paths
parent_dir = os.path.dirname(os.path.abspath(__file__))


def load_results(design_name: str) -> List[Dict[str, Any]]:
    """Load experiment results from JSON or CSV file."""
    output_dir = Path(parent_dir) / 'build' / design_name
    
    # Try JSON first
    json_file = output_dir / f'{design_name}_sa_experiments.json'
    if json_file.exists():
        with open(json_file, 'r') as f:
            return json.load(f)
    
    # Fall back to CSV
    csv_file = output_dir / f'{design_name}_sa_experiments.csv'
    if csv_file.exists():
        results = []
        with open(csv_file, 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                # Convert numeric fields
                for key in row:
                    if key in ['experiment_id', 'moves_per_temp']:
                        row[key] = int(row[key]) if row[key] else None
                    elif key in ['T_initial', 'T_final', 'alpha', 'P_refine', 'P_explore',
                                'W_initial', 'beta', 'D_refine', 'runtime_seconds',
                                'initial_hpwl', 'final_hpwl', 'improvement_percent']:
                        try:
                            row[key] = float(row[key]) if row[key] else None
                        except ValueError:
                            row[key] = None
                results.append(row)
        return results
    
    raise FileNotFoundError(
        f"Results file not found. Run experiments first:\n"
        f"  python run_sa_experiments.py {design_name}"
    )


def identify_pareto_frontier(results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Identify Pareto-optimal points (non-dominated solutions).
    
    A point is Pareto-optimal if no other point has:
    - Lower runtime AND lower HPWL, OR
    - Same runtime with lower HPWL, OR
    - Lower runtime with same HPWL
    """
    if not results:
        return []
    
    # Filter out invalid results
    valid_results = [r for r in results 
                    if r.get('runtime_seconds') is not None and 
                       r.get('final_hpwl') is not None]
    
    if not valid_results:
        return []
    
    pareto_points = []
    
    for point in valid_results:
        is_dominated = False
        runtime = point['runtime_seconds']
        hpwl = point['final_hpwl']
        
        for other in valid_results:
            if other == point:
                continue
            
            other_runtime = other['runtime_seconds']
            other_hpwl = other['final_hpwl']
            
            # Check if 'other' dominates 'point'
            # Dominated if: (other_runtime <= runtime AND other_hpwl < hpwl) OR
            #               (other_runtime < runtime AND other_hpwl <= hpwl)
            if (other_runtime <= runtime and other_hpwl < hpwl) or \
               (other_runtime < runtime and other_hpwl <= hpwl):
                is_dominated = True
                break
        
        if not is_dominated:
            pareto_points.append(point)
    
    # Sort by runtime for plotting
    pareto_points.sort(key=lambda x: x['runtime_seconds'])
    
    return pareto_points


def create_scatter_plot(results: List[Dict[str, Any]], design_name: str, 
                       output_dir: Path) -> Path:
    """
    Create a 2D scatter plot: Runtime (X) vs Final HPWL (Y).
    
    Returns:
        Path to saved plot image
    """
    # Filter valid results
    valid_results = [r for r in results 
                    if r.get('runtime_seconds') is not None and 
                       r.get('final_hpwl') is not None]
    
    if not valid_results:
        raise ValueError("No valid results to plot")
    
    runtimes = [r['runtime_seconds'] for r in valid_results]
    hpwls = [r['final_hpwl'] for r in valid_results]
    
    # Identify Pareto frontier
    pareto_points = identify_pareto_frontier(valid_results)
    pareto_runtimes = [p['runtime_seconds'] for p in pareto_points]
    pareto_hpwls = [p['final_hpwl'] for p in pareto_points]
    
    # Create figure
    fig, ax = plt.subplots(figsize=(12, 8))
    
    # Plot all points
    scatter = ax.scatter(runtimes, hpwls, c='lightblue', s=100, 
                        alpha=0.6, edgecolors='black', linewidth=1,
                        label='All Experiments', zorder=2)
    
    # Plot Pareto frontier
    if pareto_points:
        # Sort for line plot
        pareto_sorted = sorted(pareto_points, key=lambda x: x['runtime_seconds'])
        pareto_runtimes_sorted = [p['runtime_seconds'] for p in pareto_sorted]
        pareto_hpwls_sorted = [p['final_hpwl'] for p in pareto_sorted]
        
        # Plot Pareto frontier line
        ax.plot(pareto_runtimes_sorted, pareto_hpwls_sorted, 
               'r--', linewidth=2, alpha=0.7, label='Pareto Frontier', zorder=3)
        
        # Highlight Pareto points
        ax.scatter(pareto_runtimes, pareto_hpwls, c='red', s=150,
                  alpha=0.8, edgecolors='darkred', linewidth=2,
                  marker='*', label='Pareto-Optimal', zorder=4)
    
    # Find and highlight best HPWL and fastest runtime
    best_hpwl_result = min(valid_results, key=lambda r: r['final_hpwl'])
    fastest_result = min(valid_results, key=lambda r: r['runtime_seconds'])
    
    ax.scatter([best_hpwl_result['runtime_seconds']], 
              [best_hpwl_result['final_hpwl']],
              c='green', s=200, marker='D', edgecolors='darkgreen',
              linewidth=2, label='Best HPWL', zorder=5)
    
    ax.scatter([fastest_result['runtime_seconds']], 
              [fastest_result['final_hpwl']],
              c='orange', s=200, marker='s', edgecolors='darkorange',
              linewidth=2, label='Fastest Runtime', zorder=5)
    
    # Labels and title
    ax.set_xlabel('Runtime (seconds)', fontsize=14, fontweight='bold')
    ax.set_ylabel('Final HPWL (um)', fontsize=14, fontweight='bold')
    ax.set_title(f'SA Placer Knob Exploration: {design_name}\n'
                f'Runtime vs Final HPWL (Pareto Frontier)', 
                fontsize=16, fontweight='bold', pad=20)
    
    # Grid
    ax.grid(True, alpha=0.3, linestyle='--')
    ax.set_axisbelow(True)
    
    # Legend
    ax.legend(loc='best', fontsize=10, framealpha=0.9)
    
    # Add statistics text box
    stats_text = (
        f"Total Experiments: {len(valid_results)}\n"
        f"Pareto Points: {len(pareto_points)}\n"
        f"Best HPWL: {best_hpwl_result['final_hpwl']:,.0f} um\n"
        f"Fastest: {fastest_result['runtime_seconds']:.1f} s"
    )
    ax.text(0.02, 0.98, stats_text, transform=ax.transAxes,
           fontsize=10, verticalalignment='top',
           bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.8))
    
    # Tight layout
    plt.tight_layout()
    
    # Save plot
    output_dir.mkdir(parents=True, exist_ok=True)
    plot_file = output_dir / f'{design_name}_sa_pareto_plot.png'
    plt.savefig(plot_file, dpi=300, bbox_inches='tight')
    print(f"Plot saved: {plot_file}")
    
    # Also save as PDF for high quality
    plot_file_pdf = output_dir / f'{design_name}_sa_pareto_plot.pdf'
    plt.savefig(plot_file_pdf, bbox_inches='tight')
    print(f"Plot saved (PDF): {plot_file_pdf}")
    
    plt.close()
    
    return plot_file


def create_parameter_analysis_plot(results: List[Dict[str, Any]], 
                                   design_name: str, output_dir: Path):
    """
    Create additional plots showing how different parameters affect results.
    """
    valid_results = [r for r in results 
                    if r.get('runtime_seconds') is not None and 
                       r.get('final_hpwl') is not None]
    
    if not valid_results:
        return
    
    fig, axes = plt.subplots(2, 2, figsize=(16, 12))
    fig.suptitle(f'Parameter Analysis: {design_name}', 
                 fontsize=16, fontweight='bold', y=0.995)
    
    # Plot 1: alpha vs HPWL
    ax1 = axes[0, 0]
    alphas = [r['alpha'] for r in valid_results if r.get('alpha')]
    hpwls_alpha = [r['final_hpwl'] for r in valid_results if r.get('alpha')]
    ax1.scatter(alphas, hpwls_alpha, alpha=0.6, s=100, edgecolors='black')
    ax1.set_xlabel('Cooling Rate (alpha)', fontweight='bold')
    ax1.set_ylabel('Final HPWL (um)', fontweight='bold')
    ax1.set_title('Effect of Cooling Rate on HPWL')
    ax1.grid(True, alpha=0.3)
    
    # Plot 2: moves_per_temp vs Runtime
    ax2 = axes[0, 1]
    moves = [r['moves_per_temp'] for r in valid_results if r.get('moves_per_temp')]
    runtimes_moves = [r['runtime_seconds'] for r in valid_results if r.get('moves_per_temp')]
    ax2.scatter(moves, runtimes_moves, alpha=0.6, s=100, edgecolors='black', c='orange')
    ax2.set_xlabel('Moves per Temperature (N)', fontweight='bold')
    ax2.set_ylabel('Runtime (seconds)', fontweight='bold')
    ax2.set_title('Effect of Moves per Temp on Runtime')
    ax2.grid(True, alpha=0.3)
    
    # Plot 3: P_refine vs HPWL
    ax3 = axes[1, 0]
    p_refines = [r['P_refine'] for r in valid_results if r.get('P_refine')]
    hpwls_refine = [r['final_hpwl'] for r in valid_results if r.get('P_refine')]
    ax3.scatter(p_refines, hpwls_refine, alpha=0.6, s=100, edgecolors='black', c='green')
    ax3.set_xlabel('P_refine (Refine Move Probability)', fontweight='bold')
    ax3.set_ylabel('Final HPWL (um)', fontweight='bold')
    ax3.set_title('Effect of Refine/Explore Ratio on HPWL')
    ax3.grid(True, alpha=0.3)
    
    # Plot 4: alpha vs Runtime
    ax4 = axes[1, 1]
    runtimes_alpha = [r['runtime_seconds'] for r in valid_results if r.get('alpha')]
    ax4.scatter(alphas, runtimes_alpha, alpha=0.6, s=100, edgecolors='black', c='purple')
    ax4.set_xlabel('Cooling Rate (alpha)', fontweight='bold')
    ax4.set_ylabel('Runtime (seconds)', fontweight='bold')
    ax4.set_title('Effect of Cooling Rate on Runtime')
    ax4.grid(True, alpha=0.3)
    
    plt.tight_layout()
    
    analysis_file = output_dir / f'{design_name}_sa_parameter_analysis.png'
    plt.savefig(analysis_file, dpi=300, bbox_inches='tight')
    print(f"Parameter analysis plot saved: {analysis_file}")
    
    plt.close()


def print_pareto_analysis(results: List[Dict[str, Any]], pareto_points: List[Dict[str, Any]]):
    """Print analysis of Pareto frontier."""
    if not pareto_points:
        print("\nNo Pareto-optimal points found.")
        return
    
    print(f"\n{'='*80}")
    print("PARETO FRONTIER ANALYSIS")
    print(f"{'='*80}")
    print(f"\nFound {len(pareto_points)} Pareto-optimal points:")
    
    for i, point in enumerate(pareto_points, 1):
        print(f"\n  Point {i}:")
        print(f"    Runtime: {point['runtime_seconds']:.2f} seconds")
        print(f"    Final HPWL: {point['final_hpwl']:,.2f} um")
        print(f"    Parameters:")
        print(f"      alpha: {point.get('alpha', 'N/A'):.3f}")
        print(f"      moves_per_temp: {point.get('moves_per_temp', 'N/A')}")
        print(f"      P_refine: {point.get('P_refine', 'N/A'):.1%}")
        print(f"      beta: {point.get('beta', 'N/A'):.2f}")
    
    # Find best trade-offs
    print(f"\n{'='*80}")
    print("RECOMMENDATIONS")
    print(f"{'='*80}")
    
    # Best HPWL
    best_hpwl = min(pareto_points, key=lambda p: p['final_hpwl'])
    print(f"\nBest HPWL (Quality):")
    print(f"  Runtime: {best_hpwl['runtime_seconds']:.2f} seconds")
    print(f"  HPWL: {best_hpwl['final_hpwl']:,.2f} um")
    print(f"  alpha: {best_hpwl.get('alpha', 'N/A'):.3f}, "
          f"moves_per_temp: {best_hpwl.get('moves_per_temp', 'N/A')}, "
          f"P_refine: {best_hpwl.get('P_refine', 'N/A'):.1%}")
    
    # Fastest
    fastest = min(pareto_points, key=lambda p: p['runtime_seconds'])
    print(f"\nFastest Runtime (Speed):")
    print(f"  Runtime: {fastest['runtime_seconds']:.2f} seconds")
    print(f"  HPWL: {fastest['final_hpwl']:,.2f} um")
    print(f"  alpha: {fastest.get('alpha', 'N/A'):.3f}, "
          f"moves_per_temp: {fastest.get('moves_per_temp', 'N/A')}, "
          f"P_refine: {fastest.get('P_refine', 'N/A'):.1%}")
    
    # Best trade-off (closest to origin in normalized space)
    if len(pareto_points) > 1:
        runtimes = [p['runtime_seconds'] for p in pareto_points]
        hpwls = [p['final_hpwl'] for p in pareto_points]
        max_runtime = max(runtimes)
        max_hpwl = max(hpwls)
        min_runtime = min(runtimes)
        min_hpwl = min(hpwls)
        
        # Normalize and find point closest to origin
        best_tradeoff = None
        min_dist = float('inf')
        for point in pareto_points:
            norm_runtime = (point['runtime_seconds'] - min_runtime) / (max_runtime - min_runtime) if max_runtime > min_runtime else 0
            norm_hpwl = (point['final_hpwl'] - min_hpwl) / (max_hpwl - min_hpwl) if max_hpwl > min_hpwl else 0
            dist = np.sqrt(norm_runtime**2 + norm_hpwl**2)
            if dist < min_dist:
                min_dist = dist
                best_tradeoff = point
        
        if best_tradeoff:
            print(f"\nBest Trade-off (Balanced):")
            print(f"  Runtime: {best_tradeoff['runtime_seconds']:.2f} seconds")
            print(f"  HPWL: {best_tradeoff['final_hpwl']:,.2f} um")
            print(f"  alpha: {best_tradeoff.get('alpha', 'N/A'):.3f}, "
                  f"moves_per_temp: {best_tradeoff.get('moves_per_temp', 'N/A')}, "
                  f"P_refine: {best_tradeoff.get('P_refine', 'N/A'):.1%}")


def main():
    if len(sys.argv) < 2:
        print("Usage: python plot_sa_experiments.py <design_name>")
        print("Example: python plot_sa_experiments.py 6502")
        sys.exit(1)
    
    design_name = sys.argv[1]
    
    print(f"{'='*80}")
    print(f"SA PLACER KNOB EXPLORATION - PLOTTING")
    print(f"{'='*80}")
    print(f"Design: {design_name}")
    
    # Load results
    print("\nLoading experiment results...")
    try:
        results = load_results(design_name)
        print(f"Loaded {len(results)} experiment results")
    except FileNotFoundError as e:
        print(f"\nError: {e}")
        sys.exit(1)
    
    # Create plots
    output_dir = Path(parent_dir) / 'build' / design_name
    
    print("\nCreating scatter plot (Runtime vs Final HPWL)...")
    plot_file = create_scatter_plot(results, design_name, output_dir)
    
    print("\nCreating parameter analysis plots...")
    create_parameter_analysis_plot(results, design_name, output_dir)
    
    # Analyze Pareto frontier
    pareto_points = identify_pareto_frontier(results)
    print_pareto_analysis(results, pareto_points)
    
    print(f"\n{'='*80}")
    print("[SUCCESS] Plotting complete!")
    print(f"{'='*80}")
    print(f"\nPlots saved in: {output_dir}")
    print(f"  - Main plot: {design_name}_sa_pareto_plot.png")
    print(f"  - Parameter analysis: {design_name}_sa_parameter_analysis.png")
    print(f"\nAdd these plots to your README.md for Task 1.D!")


if __name__ == '__main__':
    main()