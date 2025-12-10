#!/usr/bin/env python3
"""Calculate HPWL using the SA module's own function"""

import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / 'src'))
sys.path.insert(0, str(Path(__file__).parent))

from simulated_annealing import wire_length, normalize_nets_to_tuples
from parse_design import parse_design, build_nets_by_cell

# Load placements
print("Loading placements...")
with open('build/6502/6502_placement.map') as f:
    pm = json.load(f)
    initial_placement = {k: (v['x'], v['y']) for k, v in pm['placement'].items()}

with open('build/6502/6502_simulated_annealing_placement.json') as f:
    sa_placement = {k: (v['x'], v['y']) for k, v in json.load(f).items()}

# Load netlist
print("Loading netlist...")
design_file = Path('designs/6502_mapped.json')
logical_db, _ = parse_design(str(design_file))
nets_by_cell = build_nets_by_cell(logical_db)
nets_by_cell = normalize_nets_to_tuples(nets_by_cell)

# Calculate HPWL using SA's own function
print("\nCalculating HPWL with SA's wire_length() function...")
initial_hpwl = wire_length(initial_placement, nets_by_cell)
sa_hpwl = wire_length(sa_placement, nets_by_cell)

print("\n" + "="*80)
print("CORRECT HPWL RESULTS:")
print("="*80)
print(f"Initial HPWL (greedy placer):  {initial_hpwl:>15,.2f} um  ({initial_hpwl/1000:.2f} mm)")
print(f"SA HPWL (after optimization):  {sa_hpwl:>15,.2f} um  ({sa_hpwl/1000:.2f} mm)")
print(f"Difference:                    {sa_hpwl - initial_hpwl:>15,.2f} um")
print(f"Improvement:                   {100*(initial_hpwl - sa_hpwl)/initial_hpwl:>14.2f}%")
print("="*80)

if sa_hpwl < initial_hpwl:
    print(f"\n✅ SA IMPROVED wire length by {100*(initial_hpwl - sa_hpwl)/initial_hpwl:.2f}%!")
    print(f"   Saved {initial_hpwl - sa_hpwl:,.2f} um of wire!")
elif sa_hpwl > initial_hpwl:
    print(f"\n❌ SA made wire length WORSE by {100*(sa_hpwl - initial_hpwl)/initial_hpwl:.2f}%")
    print(f"   This is unexpected with such high temperature...")
else:
    print("\n⚠️  No change in HPWL")

