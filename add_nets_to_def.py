#!/usr/bin/env python3
"""
Add NETS section to DEF file by parsing Verilog connectivity.
"""

import sys
import re
from pathlib import Path
from typing import Dict, List, Set, Tuple

def parse_verilog_nets(verilog_file: Path) -> Dict[str, List[Tuple[str, str]]]:
    """
    Parse Verilog and extract net connectivity.
    Returns: {net_name: [(instance, pin), ...]}
    """
    nets = {}
    
    with open(verilog_file, 'r') as f:
        content = f.read()
    
    # Find all wire declarations: wire net_123;
    wire_pattern = r'wire\s+(\w+)\s*;'
    for match in re.finditer(wire_pattern, content):
        net_name = match.group(1)
        nets[net_name] = []
    
    # Find all instance connections: instance_name ( .pin(net), ... );
    inst_pattern = r'(\w+)\s+(\w+)\s*\((.*?)\);'
    for match in re.finditer(inst_pattern, content, re.DOTALL):
        cell_type = match.group(1)
        inst_name = match.group(2)
        connections = match.group(3)
        
        # Skip if not a cell type
        if not cell_type.startswith('sky130_'):
            continue
        
        # Parse pin connections: .A(net_5), .Y(net_10)
        pin_pattern = r'\.(\w+)\s*\(\s*(\w+)\s*\)'
        for pin_match in re.finditer(pin_pattern, connections):
            pin_name = pin_match.group(1)
            net_name = pin_match.group(2)
            
            if net_name not in nets:
                nets[net_name] = []
            
            nets[net_name].append((inst_name, pin_name))
    
    # Find assign statements for top-level ports
    # assign net_2 = clk;
    assign_pattern = r'assign\s+(\w+)\s*=\s*(\w+)\s*;'
    for match in re.finditer(assign_pattern, content):
        lhs = match.group(1)
        rhs = match.group(2)
        # This connects a net to a port
        if lhs in nets:
            nets[lhs].append(('PIN', rhs))
        elif rhs in nets:
            nets[rhs].append(('PIN', lhs))
    
    return nets

def add_nets_to_def(def_file: Path, output_file: Path, nets: Dict[str, List[Tuple[str, str]]]):
    """Add NETS section to DEF file."""
    
    with open(def_file, 'r') as f:
        lines = f.readlines()
    
    # Find where to insert NETS (after COMPONENTS section)
    insert_idx = None
    for i, line in enumerate(lines):
        if line.strip().startswith('END COMPONENTS'):
            insert_idx = i + 1
            break
    
    if insert_idx is None:
        print("ERROR: Could not find END COMPONENTS in DEF file")
        sys.exit(1)
    
    # Generate NETS section
    nets_lines = ['\n']
    
    # Filter out nets with < 2 pins (not routable)
    routable_nets = {name: pins for name, pins in nets.items() if len(pins) >= 2}
    
    nets_lines.append(f"NETS {len(routable_nets)} ;\n")
    
    for net_name, connections in sorted(routable_nets.items()):
        nets_lines.append(f"  - {net_name}\n")
        for inst, pin in connections:
            if inst == 'PIN':
                # Top-level port
                nets_lines.append(f"    ( PIN {pin} )\n")
            else:
                # Instance pin
                nets_lines.append(f"    ( {inst} {pin} )\n")
        nets_lines.append(f"  ;\n")
    
    nets_lines.append("END NETS\n\n")
    
    # Insert NETS section
    output_lines = lines[:insert_idx] + nets_lines + lines[insert_idx:]
    
    with open(output_file, 'w') as f:
        f.writelines(output_lines)
    
    print(f"Added {len(routable_nets)} nets to DEF file")
    print(f"Output: {output_file}")

def main():
    if len(sys.argv) < 3:
        print("Usage: python add_nets_to_def.py <design_name> <output_def>")
        print("Example: python add_nets_to_def.py arith arith_with_nets.def")
        sys.exit(1)
    
    design_name = sys.argv[1]
    output_def_name = sys.argv[2]
    
    build_dir = Path('build') / design_name
    verilog_file = build_dir / f'{design_name}_renamed.v'
    def_file = build_dir / f'{design_name}_fixed.def'
    output_file = build_dir / output_def_name
    
    if not verilog_file.exists():
        print(f"ERROR: Verilog file not found: {verilog_file}")
        sys.exit(1)
    
    if not def_file.exists():
        print(f"ERROR: DEF file not found: {def_file}")
        sys.exit(1)
    
    print(f"Parsing Verilog: {verilog_file}")
    nets = parse_verilog_nets(verilog_file)
    print(f"  Found {len(nets)} nets total")
    
    routable = sum(1 for pins in nets.values() if len(pins) >= 2)
    print(f"  {routable} nets are routable (2+ pins)")
    
    print(f"\nAdding NETS to DEF: {def_file}")
    add_nets_to_def(def_file, output_file, nets)

if __name__ == '__main__':
    main()

