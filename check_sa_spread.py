import json
import numpy as np

# Load both placements
initial = json.load(open('build/6502/6502_placement.map'))
sa = json.load(open('build/6502/6502_simulated_annealing_placement.json'))

# Extract positions
init_placement = initial['placement']
init_pos = [(p['x'], p['y']) for p in init_placement.values()]
sa_pos = [(p['x'], p['y']) for p in sa.values()]

# Calculate spreads
init_x = [x for x, y in init_pos]
init_y = [y for x, y in init_pos]
sa_x = [x for x, y in sa_pos]
sa_y = [y for x, y in sa_pos]

print(f"Initial placement: {len(init_placement)} cells")
print(f"SA placement: {len(sa)} cells")
print()
print(f"Initial spread (std dev):")
print(f"  X: {np.std(init_x):.1f} um")
print(f"  Y: {np.std(init_y):.1f} um")
print()
print(f"SA spread (std dev):")
print(f"  X: {np.std(sa_x):.1f} um")
print(f"  Y: {np.std(sa_y):.1f} um")
print()
print(f"Center of mass:")
print(f"  Initial: ({np.mean(init_x):.1f}, {np.mean(init_y):.1f})")
print(f"  SA:      ({np.mean(sa_x):.1f}, {np.mean(sa_y):.1f})")

