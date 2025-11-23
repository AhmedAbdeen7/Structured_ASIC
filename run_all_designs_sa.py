#!/usr/bin/env python3
"""
Run SA experiments for all designs.

This script runs simulated annealing experiments for all available designs
and generates all visualizations (heatmap, histogram, scatter plots).

Usage:
    python run_all_designs_sa.py [--num-experiments N] [--skip-plots]
    
Example:
    python run_all_designs_sa.py --num-experiments 10
"""

import sys
import os
import subprocess
from pathlib import Path

# Available designs
DESIGNS = ['6502', 'aes_128', 'arith', 'z80']

def run_command(cmd, description):
    """Run a command and handle errors."""
    print(f"\n{'='*80}")
    print(f"{description}")
    print(f"{'='*80}")
    print(f"Running: {' '.join(cmd)}")
    print(f"{'='*80}\n")
    
    result = subprocess.run(cmd, cwd=os.getcwd())
    if result.returncode != 0:
        print(f"\nERROR: {description} failed with exit code {result.returncode}")
        return False
    return True

def main():
    import argparse
    
    parser = argparse.ArgumentParser(
        description='Run SA experiments for all designs',
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument('--num-experiments', type=int, default=10,
                       help='Number of SA experiments per design (default: 10)')
    parser.add_argument('--skip-plots', action='store_true',
                       help='Skip generating scatter plots (faster)')
    parser.add_argument('--skip-visualizations', action='store_true',
                       help='Skip generating heatmaps and histograms (faster)')
    
    args = parser.parse_args()
    
    print("="*80)
    print("RUNNING SA EXPERIMENTS FOR ALL DESIGNS")
    print("="*80)
    print(f"Designs: {', '.join(DESIGNS)}")
    print(f"Experiments per design: {args.num_experiments}")
    print("="*80)
    
    results = {}
    
    for design in DESIGNS:
        print(f"\n\n{'#'*80}")
        print(f"# PROCESSING DESIGN: {design}")
        print(f"{'#'*80}\n")
        
        # Step 1: Run SA experiments
        if not run_command(
            ['python', 'run_sa_experiments.py', design, '--num-experiments', str(args.num_experiments)],
            f"SA Experiments for {design}"
        ):
            print(f"WARNING: Failed to run SA experiments for {design}")
            results[design] = 'FAILED'
            continue
        
        # Step 2: Generate scatter plot
        if not args.skip_plots:
            if not run_command(
                ['python', 'plot_sa_experiments.py', design],
                f"Scatter Plot for {design}"
            ):
                print(f"WARNING: Failed to generate scatter plot for {design}")
        
        # Step 3: Generate heatmap and histogram
        if not args.skip_visualizations:
            if not run_command(
                ['python', 'src/visualize_placement_standalone.py', design],
                f"Visualizations for {design}"
            ):
                print(f"WARNING: Failed to generate visualizations for {design}")
        
        results[design] = 'SUCCESS'
    
    # Print summary
    print("\n\n" + "="*80)
    print("SUMMARY")
    print("="*80)
    for design, status in results.items():
        status_symbol = "[OK]" if status == 'SUCCESS' else "[FAIL]"
        print(f"  {status_symbol} {design}: {status}")
    print("="*80)
    
    print("\nAll output files are in build/<design>/ directories:")
    for design in DESIGNS:
        if results.get(design) == 'SUCCESS':
            print(f"\n  {design}:")
            print(f"    - build/{design}/{design}.map")
            print(f"    - build/{design}/{design}_density.png")
            print(f"    - build/{design}/{design}_net_length.png")
            print(f"    - build/{design}/{design}_sa_pareto_plot.png")
            print(f"    - build/{design}/{design}_sa_parameter_analysis.png")
    
    print("\n" + "="*80)
    print("COMPLETE!")
    print("="*80)

if __name__ == '__main__':
    main()

