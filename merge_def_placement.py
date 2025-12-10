#!/usr/bin/env python3
"""Merge new T=500k placement positions into old DEF with nets"""

# Read new DEF with T=500k positions (no nets)
with open('build/6502/6502_fixed.def') as f:
    new_def_lines = f.readlines()

# Read old DEF with nets (old positions)
with open('build/6502/6502_with_nets.def') as f:
    old_def_lines = f.readlines()

# Extract component positions from new DEF
new_positions = {}
in_components = False
for line in new_def_lines:
    if line.strip().startswith('COMPONENTS'):
        in_components = True
        continue
    if line.strip().startswith('END COMPONENTS'):
        break
    if in_components and line.strip().startswith('- '):
        parts = line.strip().split()
        if len(parts) >= 9:
            comp_name = parts[1]
            # Format: - NAME TYPE + FIXED ( X Y ) ORIENT ;
            # parts: ['-', 'NAME', 'TYPE', '+', 'FIXED', '(', 'X', 'Y', ')', 'ORIENT', ';']
            x = parts[6]
            y = parts[7]
            orient = parts[9]
            new_positions[comp_name] = (x, y, orient)

print(f"Extracted {len(new_positions)} component positions from new DEF")

# Update old DEF with new positions
output_lines = []
in_components = False
for line in old_def_lines:
    if line.strip().startswith('COMPONENTS'):
        in_components = True
        output_lines.append(line)
        continue
    if line.strip().startswith('END COMPONENTS'):
        in_components = False
        output_lines.append(line)
        continue
    
    if in_components and line.strip().startswith('- '):
        parts = line.strip().split()
        comp_name = parts[1]
        if comp_name in new_positions:
            x, y, orient = new_positions[comp_name]
            # Reconstruct line with new position
            cell_type = parts[2]
            # Format: - NAME CELLTYPE + FIXED ( X Y ) ORIENT ;
            new_line = f"  - {comp_name} {cell_type} + FIXED ( {x} {y} ) {orient} ;\n"
            output_lines.append(new_line)
        else:
            output_lines.append(line)
    else:
        output_lines.append(line)

# Write merged DEF
with open('build/6502/6502_t500k_with_nets.def', 'w') as f:
    f.writelines(output_lines)

print(f"Created build/6502/6502_t500k_with_nets.def with T=500k positions + nets!")

