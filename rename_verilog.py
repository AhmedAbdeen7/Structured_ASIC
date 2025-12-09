#!/usr/bin/env python3
"""
Phase 4: Rename Verilog Instances

This script renames Verilog instances in the _final.v file based on the placement map.
It maps logical instance names to physical slot names from the .map file.

Usage: python rename_verilog.py --design_name <name> [options]
Example: python rename_verilog.py --design_name 6502
"""

import re
import json
import os
import argparse
from pathlib import Path


def parse_placement_map(map_file: Path) -> dict:
    """Parses the placement map file and returns a dictionary mapping logical cell names to physical slot names."""
    with open(map_file, 'r') as f:
        data = json.load(f)
    
    placement_map = {}
    
    # Extract placement mappings
    if 'placement' in data:
        for logical_name, info in data['placement'].items():
            if isinstance(info, dict) and 'slot_name' in info:
                placement_map[logical_name] = info['slot_name']
    
    # Also add CTS buffers from the map file if they exist
    if 'cts_buffers' in data:
        for buf_slot in data['cts_buffers']:
            # The logical name for CTS buffers is typically 'cts_buf_SLOTNAME'
            # In eco_generator, it's f"cts_buf_{buf_slot}"
            logical_name = f"cts_buf_{buf_slot}"
            placement_map[logical_name] = buf_slot
    
    # Add tie-low conb cell
    if 'conb_slot' in data and data['conb_slot']:
        placement_map["tie_low_conb"] = data['conb_slot']
    
    return placement_map


def rename_verilog_instances(final_v_file: Path, placement_map: dict) -> list:
    """Reads the _final.v file and renames instances based on the placement map.
    
    Returns a list of lines for the _renamed.v file.
    """
    renamed_lines = []
    
    with open(final_v_file, 'r') as f:
        content = f.read()
    
    # Sort placement_map by key length (longest first) to avoid partial replacements
    # e.g., replace "cts_buf_T0Y0__R0_BUF_0" before "cts_buf_T0Y0"
    sorted_mappings = sorted(placement_map.items(), key=lambda x: len(x[0]), reverse=True)
    
    # Process line by line to preserve structure
    lines = content.split('\n')
    
    for line in lines:
        modified_line = line
        
        # Only process lines that contain instance declarations
        # Pattern: cell_type instance_name (
        # We want to replace instance_name with physical slot name
        
        for logical_name, physical_name in sorted_mappings:
            # Use word boundaries to ensure we only replace complete instance names
            # Pattern: word boundary + logical_name + word boundary
            # But we need to be careful - instance names can appear in:
            # 1. Instance declarations: "cell_type instance_name ("
            # 2. Comments: "// instance_name"
            # 3. Wire names: "wire instance_name;"
            # 4. Port connections: ".port(instance_name)"
            
            # More precise pattern: instance name followed by opening parenthesis or semicolon
            # This targets instance declarations and wire declarations
            pattern = r'\b' + re.escape(logical_name) + r'\b(?=\s*[\(;])'
            
            # Replace only if it's an instance declaration or wire declaration
            # Check if this line looks like an instance/wire declaration
            if re.search(r'\b(sky130_fd_sc_hd__\w+|wire)\s+' + re.escape(logical_name) + r'\b', line):
                modified_line = re.sub(pattern, physical_name, modified_line)
            # Also handle port connections: .port(instance_name) or .port(instance_name)
            elif re.search(r'\.\w+\s*\(\s*' + re.escape(logical_name) + r'\s*\)', line):
                pattern_port = r'\b' + re.escape(logical_name) + r'\b(?=\s*\))'
                modified_line = re.sub(pattern_port, physical_name, modified_line)
        
        renamed_lines.append(modified_line)
    
    return renamed_lines


def main():
    parser = argparse.ArgumentParser(description="Rename Verilog instances based on placement map.")
    parser.add_argument("--design_name", required=True, help="Name of the design.")
    parser.add_argument("--build_dir", default="build", help="Build directory.")
    
    args = parser.parse_args()
    
    design_build_dir = Path(args.build_dir) / args.design_name
    final_v_file = design_build_dir / f'{args.design_name}_final.v'
    map_file = design_build_dir / f'{args.design_name}.map'
    renamed_v_file = design_build_dir / f'{args.design_name}_renamed.v'
    
    if not final_v_file.exists():
        print(f"Error: _final.v file not found at {final_v_file}")
        print(f"  Run Phase 3 (eco_generator.py) first to generate {final_v_file}")
        exit(1)
    
    if not map_file.exists():
        print(f"Error: .map file not found at {map_file}")
        print(f"  Expected placement map file from Phase 3")
        exit(1)
    
    # Parse placement map
    print(f"Loading placement map from {map_file}...")
    placement_map = parse_placement_map(map_file)
    print(f"  Found {len(placement_map)} instance mappings")
    
    # Rename instances in Verilog
    print(f"Renaming instances in {final_v_file}...")
    renamed_lines = rename_verilog_instances(final_v_file, placement_map)
    
    # Write renamed Verilog
    os.makedirs(design_build_dir, exist_ok=True)
    with open(renamed_v_file, 'w') as f:
        f.write('\n'.join(renamed_lines))
    
    print(f"Generated renamed Verilog netlist: {renamed_v_file}")
    print(f"  Total mappings applied: {len(placement_map)}")


if __name__ == "__main__":
    main()

