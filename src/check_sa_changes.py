#!/usr/bin/env python3
"""Check if SA actually moved any cells"""

import json

# Load initial placement from placer.py
with open('build/6502/6502_placement.map') as f:
    pm = json.load(f)
    initial = pm['placement']

# Load SA output
with open('build/6502/6502_simulated_annealing_placement.json') as f:
    sa = json.load(f)

# Find cells that moved
moved = []
for k in initial:
    if k in sa:
        if initial[k]['x'] != sa[k]['x'] or initial[k]['y'] != sa[k]['y']:
            moved.append((k, (initial[k]['x'], initial[k]['y']), (sa[k]['x'], sa[k]['y'])))

print(f"Total cells: {len(initial)}")
print(f"Cells that MOVED: {len(moved)}")
print(f"Percentage moved: {100*len(moved)/len(initial):.2f}%")

if len(moved) > 0:
    print(f"\nFirst 5 moved cells:")
    for k, before, after in moved[:5]:
        print(f"  {k}: {before} -> {after}")
else:
    print("\n⚠️  WARNING: SA did NOT move any cells!")
    print("   This means the initial greedy placement was already optimal")
    print("   OR the fabric constraints are too restrictive for swaps.")

