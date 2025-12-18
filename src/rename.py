#!/usr/bin/env python3
"""
Phase 4: Verilog Instance Renamer

Parses _final.v and .map files. Renames every Verilog instance to match its 
assigned physical slot name from the placement map.

Usage: python rename.py <design_name>
Example: python rename.py 6502
"""

import sys
import os
import json
import re
from pathlib import Path
from typing import Dict, Set, Tuple

# Setup paths to import from parent directory
parent_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, parent_dir)


def load_placement_map(map_file: Path) -> Dict[str, str]:
    """
    Load placement map and build mapping from logical cell name to physical slot name.
    
    Returns: {logical_name: physical_slot_name}
    """
    if not map_file.exists():
        print(f"Error: Placement map not found: {map_file}", file=sys.stderr)
        sys.exit(1)
    
    with open(map_file, 'r') as f:
        data = json.load(f)
    
    # Extract placement dict
    if 'placement' in data:
        placement = data['placement']
    else:
        placement = data
    
    # Build mapping
    name_mapping = {}
    for cell_name, place_info in placement.items():
        if isinstance(place_info, dict):
            slot_name = place_info.get('slot_name', cell_name)
            name_mapping[cell_name] = slot_name
        else:
            # If place_info is not a dict, use cell_name as both logical and physical
            name_mapping[cell_name] = cell_name
    
    # Handle CTS buffers (they have "cts_buf_" prefix in placement)
    for cell_name, place_info in placement.items():
        if isinstance(place_info, dict) and cell_name.startswith('cts_buf_'):
            # Extract the actual buffer slot name
            slot_name = place_info.get('slot_name', cell_name.replace('cts_buf_', ''))
            name_mapping[cell_name] = slot_name
    
    # Handle tie_low_conb
    for cell_name, place_info in placement.items():
        if isinstance(place_info, dict) and cell_name == 'tie_low_conb':
            slot_name = place_info.get('slot_name', cell_name)
            name_mapping[cell_name] = slot_name
    
    return name_mapping


def parse_verilog_instances(verilog_content: str) -> Dict[str, Tuple[str, int]]:
    """
    Parse Verilog file to find all instance declarations.
    
    Returns: {instance_name: (cell_type, line_number)}
    """
    instances = {}
    
    # Pattern to match instance declarations:
    # cell_type instance_name ( ... );
    # Handles multi-line declarations
    pattern = r'^\s*([a-zA-Z_][a-zA-Z0-9_]*)\s+([a-zA-Z_][a-zA-Z0-9_]*)\s*\('
    
    lines = verilog_content.split('\n')
    for line_num, line in enumerate(lines, 1):
        match = re.search(pattern, line)
        if match:
            cell_type = match.group(1)
            instance_name = match.group(2)
            instances[instance_name] = (cell_type, line_num)
    
    return instances


def rename_verilog_instances(verilog_content: str, name_mapping: Dict[str, str]) -> str:
    """
    Rename all instances in Verilog content according to name_mapping.
    
    Returns: Modified Verilog content
    """
    # First, collect all instance names that need to be replaced
    instances_to_rename = {}
    for logical_name, physical_name in name_mapping.items():
        if logical_name != physical_name:
            instances_to_rename[logical_name] = physical_name
    
    if not instances_to_rename:
        # No renaming needed
        return verilog_content
    
    # Sort by length (longest first) to avoid partial replacements
    sorted_names = sorted(instances_to_rename.items(), key=lambda x: len(x[0]), reverse=True)
    
    modified_content = verilog_content
    
    # Replace each instance name using word boundaries
    # This ensures we don't replace parts of other names
    for logical_name, physical_name in sorted_names:
        # Use word boundary to match whole words only
        # Pattern: \b matches word boundaries
        pattern = r'\b' + re.escape(logical_name) + r'\b'
        modified_content = re.sub(pattern, physical_name, modified_content)
    
    return modified_content


def rename_verilog_file(input_file: Path, output_file: Path, name_mapping: Dict[str, str]):
    """Rename instances in Verilog file"""
    with open(input_file, 'r') as f:
        verilog_content = f.read()
    
    # Parse instances to verify
    instances = parse_verilog_instances(verilog_content)
    
    print(f"  Found {len(instances)} instances in Verilog")
    
    # Count how many will be renamed
    renamed_count = 0
    for instance_name in instances.keys():
        if instance_name in name_mapping and name_mapping[instance_name] != instance_name:
            renamed_count += 1
    
    print(f"  Will rename {renamed_count} instances")
    
    # Rename instances
    modified_content = rename_verilog_instances(verilog_content, name_mapping)
    
    # Write output
    with open(output_file, 'w') as f:
        f.write(modified_content)
    
    print(f"  Renamed instances and saved to: {output_file}")


def main():
    if len(sys.argv) < 2:
        print("Usage: python rename.py <design_name>")
        print("Example: python rename.py 6502")
        sys.exit(1)
    
    design_name = sys.argv[1]
    
    print("="*80)
    print(f"VERILOG INSTANCE RENAMER")
    print(f"Design: {design_name}")
    print("="*80)
    
    # Setup file paths
    build_dir = Path('build') / design_name
    final_verilog_file = build_dir / f'{design_name}_final.v'
    placement_map_file = build_dir / f'{design_name}_placement.map'
    output_file = build_dir / f'{design_name}_renamed.v'
    
    # Check files
    if not final_verilog_file.exists():
        print(f"Error: Final Verilog file not found: {final_verilog_file}")
        print("  Run eco_generator.py first to generate _final.v")
        sys.exit(1)
    
    if not placement_map_file.exists():
        print(f"Error: Placement map file not found: {placement_map_file}")
        print("  Run eco_generator.py first to generate .map")
        sys.exit(1)
    
    # Load placement map
    print("\nLoading placement map...")
    name_mapping = load_placement_map(placement_map_file)
    print(f"  Loaded {len(name_mapping)} name mappings")
    
    # Show some example mappings
    example_count = 0
    for logical_name, physical_name in name_mapping.items():
        if logical_name != physical_name and example_count < 5:
            print(f"    {logical_name} -> {physical_name}")
            example_count += 1
    
    # Rename Verilog instances
    print("\n=== Renaming Verilog instances ===")
    rename_verilog_file(final_verilog_file, output_file, name_mapping)
    
    print("\n" + "="*80)
    print("RENAMING COMPLETE")
    print("="*80)
    print(f"  Input:  {final_verilog_file}")
    print(f"  Output: {output_file}")
    print("="*80)


if __name__ == '__main__':
    main()

