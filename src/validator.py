#!/usr/bin/env python3
"""
Phase 1 Validator - checks if a design fits on the fabric

Usage: python validator.py <design_name>
Example: python validator.py 6502
"""

import sys
import os
import json
from pathlib import Path
from collections import Counter
from typing import Dict, List, Any, Tuple
import yaml

# Setup paths to import from parent directory
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, parent_dir)

# Import existing parsers
from parse_design import parse_design, LogicalDb


def load_yaml(file_path: Path) -> Dict[str, Any]:
    """Load a YAML file"""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f)
    except FileNotFoundError:
        print(f"Can't find {file_path}", file=sys.stderr)
        sys.exit(1)
    except yaml.YAMLError as e:
        print(f"Problem reading {file_path}: {e}", file=sys.stderr)
        sys.exit(1)


def build_template_to_celltype_map(tile_definition: Dict[str, Any]) -> Dict[str, str]:
    """Figure out which template names map to which actual cell types"""
    template_map = {}
    cells = tile_definition.get('cells', [])
    for cell_template in cells:
        template_name = cell_template.get('template_name', '')
        cell_type = cell_template.get('cell_type', '')
        if template_name and cell_type:
            template_map[template_name] = cell_type
    return template_map


def count_fabric_cells(fabric_cells_data: Dict[str, Any], 
                       fabric_metadata: Dict[str, Any]) -> Dict[str, int]:
    """Count how many of each cell type we have available on the fabric"""
    
    # The YAML structure is nested, handle that
    if 'fabric_cells_by_tile' in fabric_cells_data:
        data = fabric_cells_data['fabric_cells_by_tile']
    else:
        data = fabric_cells_data
    
    tiles = data.get('tiles', {})
    tile_definition = fabric_metadata.get('tile_definition', {})
    template_map = build_template_to_celltype_map(tile_definition)
    
    cell_type_count = Counter()
    
    # Go through every tile and count cells
    for tile_name, tile_data in tiles.items():
        cells = tile_data.get('cells', [])
        for cell in cells:
            cell_name = cell.get('name', '')
            
            # Cell names look like: T0Y0__R0_TAP_0, we need the R0_TAP_0 part
            if '__' in cell_name:
                template_name = cell_name.split('__', 1)[1]
            else:
                template_name = cell_name
            
            # Look up what type this cell is
            cell_type = template_map.get(template_name, '')
            
            # If not in map, try to guess from the name
            if not cell_type:
                cell_type = infer_cell_type_from_name(template_name)
            
            if cell_type:
                cell_type_count[cell_type] += 1
    
    return dict(cell_type_count)


def infer_cell_type_from_name(template_name: str) -> str:
    """Try to guess the cell type from its name"""
    if 'NAND' in template_name:
        return 'sky130_fd_sc_hd__nand2_2'
    elif 'OR' in template_name:
        return 'sky130_fd_sc_hd__or2_2'
    elif 'AND' in template_name:
        return 'sky130_fd_sc_hd__and2_2'
    elif 'INV' in template_name:
        return 'sky130_fd_sc_hd__clkinv_2'
    elif 'BUF' in template_name:
        return 'sky130_fd_sc_hd__clkbuf_4'
    elif 'TAP' in template_name:
        return 'sky130_fd_sc_hd__tapvpwrvgnd_1'
    elif 'DECAP' in template_name:
        # Decap cells come in two sizes
        if 'DECAP_3' in template_name or 'R2_DECAP_0' in template_name or 'R3_DECAP_0' in template_name:
            return 'sky130_fd_sc_hd__decap_3'
        else:
            return 'sky130_fd_sc_hd__decap_4'
    elif 'CONB' in template_name:
        return 'sky130_fd_sc_hd__conb_1'
    elif 'DFBBP' in template_name:
        return 'sky130_fd_sc_hd__dfbbp_1'
    elif 'FILL' in template_name:
        return 'sky130_fd_sc_hd__fill_1'
    return ''


def count_design_cells(logical_db: LogicalDb) -> Dict[str, int]:
    """Count what cells the design needs"""
    cell_type_count = Counter()
    
    for cell_name, cell in logical_db.cells.items():
        cell_type = cell.cell_type
        if cell_type:
            cell_type_count[cell_type] += 1
    
    return dict(cell_type_count)


def validate_design_on_fabric(fabric_available: Dict[str, int],
                               design_required: Dict[str, int],
                               logical_db: LogicalDb = None) -> Tuple[bool, List[str]]:
    """Check if we have enough cells on the fabric for this design"""
    is_valid = True
    errors = []
    
    # Check for invalid cell types (cell types in design that don't exist in fabric)
    if logical_db:
        invalid_cell_types = []
        for cell_name, cell in logical_db.cells.items():
            cell_type = cell.cell_type
            if cell_type and cell_type not in fabric_available:
                invalid_cell_types.append((cell_name, cell_type))
        
        if invalid_cell_types:
            is_valid = False
            # Group by cell type for cleaner error messages
            invalid_by_type = Counter(cell_type for _, cell_type in invalid_cell_types)
            for invalid_type, count in invalid_by_type.items():
                short_name = invalid_type.replace('sky130_fd_sc_hd__', '')
                errors.append(
                    f"Invalid cell type in design: {short_name} ({invalid_type}) - "
                    f"used by {count} cell(s) but not available in fabric"
                )
    
    # Check each cell type the design needs
    for cell_type, required_count in design_required.items():
        available_count = fabric_available.get(cell_type, 0)
        
        if required_count > available_count:
            is_valid = False
            shortage = required_count - available_count
            short_name = cell_type.replace('sky130_fd_sc_hd__', '')
            errors.append(
                f"Not enough {short_name}: need {required_count}, only have {available_count} "
                f"(short by {shortage})"
            )
    
    return is_valid, errors


def print_utilization_report(fabric_available: Dict[str, int],
                            design_required: Dict[str, int],
                            design_name: str):
    """Print how much of the fabric we're using"""
    print("\n" + "="*80)
    print(f"FABRIC UTILIZATION - {design_name}")
    print("="*80)
    
    # Split cells into logic (the actual computing gates) and infrastructure (power, etc.)
    all_cell_types = sorted(set(fabric_available.keys()) | set(design_required.keys()))
    
    logic_types = []
    infra_types = []
    
    for cell_type in all_cell_types:
        if any(x in cell_type for x in ['tap', 'decap', 'fill', 'conb']):
            infra_types.append(cell_type)
        else:
            logic_types.append(cell_type)
    
    # Show the logic cells first
    print("\n" + "+"+ "-"*78 + "+")
    print("| LOGIC CELLS (the gates that do actual work)" + " "*33 + "|")
    print("+" + "-"*78 + "+")
    print(f"| {'Cell Type':<50} {'Used/Available':<15} {'% Used':>10} |")
    print("+" + "-"*78 + "+")
    
    total_logic_required = 0
    total_logic_available = 0
    
    for cell_type in sorted(logic_types):
        required = design_required.get(cell_type, 0)
        available = fabric_available.get(cell_type, 0)
        
        total_logic_required += required
        total_logic_available += available
        
        if available > 0:
            utilization = (required / available) * 100
            util_str = f"{utilization:>5.1f}%"
        else:
            utilization = 0.0
            util_str = "  N/A"
        
        # Add warning if getting full
        status = ""
        if required > available:
            status = " [OVER!]"
        elif utilization > 90:
            status = " [HIGH]"
        elif utilization > 70:
            status = " [MED]"
        
        # Drop the long sky130 prefix for readability
        short_name = cell_type.replace('sky130_fd_sc_hd__', '')
        
        print(f"| {short_name:<50} {required:>6}/{available:<8} {util_str:>10} {status:<7}|")
    
    print("+" + "-"*78 + "+")
    
    # Infrastructure cells (power, ground, tie-offs, etc.)
    print("\n" + "+" + "-"*78 + "+")
    print("| INFRASTRUCTURE (power, ground, etc.)" + " "*40 + "|")
    print("+" + "-"*78 + "+")
    print(f"| {'Cell Type':<50} {'Used/Available':<15} {'% Used':>10} |")
    print("+" + "-"*78 + "+")
    
    total_infra_required = 0
    total_infra_available = 0
    
    for cell_type in sorted(infra_types):
        required = design_required.get(cell_type, 0)
        available = fabric_available.get(cell_type, 0)
        
        total_infra_required += required
        total_infra_available += available
        
        if available > 0:
            utilization = (required / available) * 100
            util_str = f"{utilization:>5.1f}%"
        else:
            utilization = 0.0
            util_str = "  N/A"
        
        short_name = cell_type.replace('sky130_fd_sc_hd__', '')
        print(f"| {short_name:<50} {required:>6}/{available:<8} {util_str:>10}       |")
    
    print("+" + "-"*78 + "+")
    
    # Print overall summary
    total_required = total_logic_required + total_infra_required
    total_available = total_logic_available + total_infra_available
    overall_util = (total_required / total_available * 100) if total_available > 0 else 0
    
    print("\n" + "+" + "-"*78 + "+")
    print("| SUMMARY" + " "*70 + "|")
    print("+" + "-"*78 + "+")
    print(f"| Logic cells:        {total_logic_required:>8} / {total_logic_available:<8} ({total_logic_required/total_logic_available*100:>5.1f}%)                       |")
    print(f"| Infrastructure:     {total_infra_required:>8} / {total_infra_available:<8} ({total_infra_required/total_infra_available*100 if total_infra_available > 0 else 0:>5.1f}%)                       |")
    print(f"| TOTAL:              {total_required:>8} / {total_available:<8} ({overall_util:>5.1f}%)                       |")
    print("+" + "-"*78 + "+")
    
    print()


def print_pin_summary(pins_data: Dict[str, Any], design_name: str):
    """Show how many I/O pins we have"""
    pin_placement = pins_data.get('pin_placement', {})
    pins = pin_placement.get('pins', [])
    
    pins_by_side = Counter()
    for pin in pins:
        side = pin.get('side', 'unknown')
        pins_by_side[side] += 1
    
    print("+" + "-"*78 + "+")
    print("| I/O PINS AVAILABLE" + " "*59 + "|")
    print("+" + "-"*78 + "+")
    print(f"| Total pins: {len(pins):>4}                                                            |")
    for side in ['north', 'south', 'east', 'west']:
        count = pins_by_side.get(side, 0)
        print(f"|   {side:<6} side: {count:>4} pins                                                    |")
    print("+" + "-"*78 + "+")
    print()


def main():
    if len(sys.argv) < 2:
        print("Usage: python validator.py <design_name>")
        print("Example: python validator.py 6502")
        sys.exit(1)
    
    design_name = sys.argv[1]
    
    # Setup file paths
    fabric_dir = Path('fabric')
    fabric_path = fabric_dir / 'fabric.yaml'
    fabric_cells_path = fabric_dir / 'fabric_cells.yaml'
    pins_path = fabric_dir / 'pins.yaml'
    designs_dir = Path('designs')
    design_file = designs_dir / f'{design_name}_mapped.json'
    
    print(f"\n{'='*80}")
    print(f"Checking if {design_name} fits on the fabric...")
    print(f"{'='*80}\n")
    
    print("Step 1: Looking for input files...")
    
    missing_files = []
    for path, desc in [
        (fabric_path, "Fabric metadata"),
        (fabric_cells_path, "Fabric cells"),
        (pins_path, "Pins"),
        (design_file, f"{design_name} netlist")
    ]:
        if path.exists():
            print(f"  Found: {desc}")
        else:
            print(f"  Missing: {desc} - {path}")
            missing_files.append(str(path))
    
    if missing_files:
        print(f"\nCouldn't find these files:")
        for f in missing_files:
            print(f"  - {f}")
        sys.exit(1)
    
    print("\nStep 2: Loading fabric database...")
    
    fabric_data = load_yaml(fabric_path)
    fabric_cells_data = load_yaml(fabric_cells_path)
    pins_data = load_yaml(pins_path)
    
    # Count what's available on the fabric
    fabric_available = count_fabric_cells(fabric_cells_data, fabric_data)
    print(f"  Loaded {sum(fabric_available.values()):,} cells from fabric")
    print(f"  Got {len(fabric_available)} different cell types")
    
    print_pin_summary(pins_data, design_name)
    
    print("Step 3: Reading the design...")
    
    logical_db, netlist_graph = parse_design(design_file)
    
    # Count what the design needs
    design_required = count_design_cells(logical_db)
    print(f"  Design needs {sum(design_required.values()):,} cells")
    print(f"  Uses {len(design_required)} different types")
    
    print("\nStep 4: Checking if it fits...")
    
    # Do the validation (pass logical_db to check for invalid cell types)
    is_valid, errors = validate_design_on_fabric(fabric_available, design_required, logical_db)
    
    # Show the utilization report
    print_utilization_report(fabric_available, design_required, design_name)
    
    # Show the result
    if is_valid:
        print("+" + "="*78 + "+")
        print("|" + " "*30 + "PASS!" + " "*44 + "|")
        print("|" + " "*78 + "|")
        print("|" + f"  {design_name} will fit on the fabric!".ljust(78) + "|")
        print("|" + "  All cell types have enough slots available.".ljust(78) + "|")
        print("+" + "="*78 + "+")
        print()
        sys.exit(0)
    else:
        print("+" + "="*78 + "+")
        print("|" + " "*30 + "FAIL" + " "*44 + "|")
        print("|" + " "*78 + "|")
        print("|" + f"  {design_name} won't fit on the fabric.".ljust(78) + "|")
        print("+" + "="*78 + "+")
        print()
        print("Problems found:")
        for i, error in enumerate(errors, 1):
            print(f"  {i}. {error}")
        print()
        sys.exit(1)


if __name__ == '__main__':
    main()

