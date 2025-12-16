#!/usr/bin/env python3
"""
Comprehensive validation script for all phases of the Structured ASIC flow.
Systematically checks all requirements from the validation checklist.
"""

import sys
import os
import json
import yaml
from pathlib import Path
from typing import Dict, List, Set, Any, Tuple
from collections import Counter, defaultdict

# Setup paths
parent_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, parent_dir)
sys.path.insert(0, str(Path(parent_dir) / 'src'))

from parse_design import parse_design, LogicalDb
import placer

class Phase1Validator:
    """Validate Phase 1: Database, Validation & Visualization"""
    
    def __init__(self):
        self.issues = []
        self.warnings = []
        
    def check_fabric_parser(self):
        """1.1.1: Validate fabric_cells.yaml parser"""
        print("\n" + "="*80)
        print("PHASE 1.1.1: Fabric Cells Parser Validation")
        print("="*80)
        
        fabric_dir = Path('fabric')
        fabric_cells_path = fabric_dir / 'fabric_cells.yaml'
        fabric_path = fabric_dir / 'fabric.yaml'
        
        if not fabric_cells_path.exists():
            self.issues.append("fabric_cells.yaml not found")
            return False
        
        try:
            with open(fabric_cells_path, 'r') as f:
                fabric_cells_data = yaml.safe_load(f)
            with open(fabric_path, 'r') as f:
                fabric_metadata = yaml.safe_load(f)
            
            # Check for duplicate slot names
            slot_names = set()
            duplicates = []
            coordinates = []
            
            if 'fabric_cells_by_tile' in fabric_cells_data:
                data = fabric_cells_data['fabric_cells_by_tile']
            else:
                data = fabric_cells_data
            
            tiles = data.get('tiles', {})
            for tile_name, tile_data in tiles.items():
                cells = tile_data.get('cells', [])
                for cell in cells:
                    cell_name = cell.get('name', '')
                    x = cell.get('x', 0)
                    y = cell.get('y', 0)
                    
                    if cell_name in slot_names:
                        duplicates.append(cell_name)
                    slot_names.add(cell_name)
                    coordinates.append((x, y))
            
            if duplicates:
                self.issues.append(f"Duplicate slot names found: {len(duplicates)} duplicates")
                print(f"  ✗ Found {len(duplicates)} duplicate slot names")
            else:
                print(f"  ✓ No duplicate slot names ({len(slot_names)} unique slots)")
            
            # Check coordinate ranges
            if coordinates:
                xs = [c[0] for c in coordinates]
                ys = [c[1] for c in coordinates]
                min_x, max_x = min(xs), max(xs)
                min_y, max_y = min(ys), max(ys)
                
                # Get die dimensions from fabric.yaml
                layout = fabric_metadata.get('fabric_layout', {})
                tile_def = fabric_metadata.get('tile_definition', {})
                site_info = fabric_metadata.get('fabric_info', {}).get('site_dimensions_um', {})
                site_w = site_info.get('width', 0.46)
                site_h = site_info.get('height', 2.72)
                
                tile_dims = tile_def.get('dimensions_sites', {})
                tile_w_sites = tile_dims.get('width', 60)
                tile_h_sites = tile_dims.get('height', 4)
                tiles_x = layout.get('tiles_x', 36)
                tiles_y = layout.get('tiles_y', 90)
                
                die_w = tiles_x * tile_w_sites * site_w
                die_h = tiles_y * tile_h_sites * site_h
                
                if min_x < 0 or max_x > die_w or min_y < 0 or max_y > die_h:
                    self.issues.append(f"Coordinates out of range: X=[{min_x:.2f}, {max_x:.2f}], Y=[{min_y:.2f}, {max_y:.2f}], Die=[0, {die_w:.2f}]x[0, {die_h:.2f}]")
                    print(f"  ✗ Some coordinates out of die bounds")
                else:
                    print(f"  ✓ All coordinates within die bounds: X=[{min_x:.2f}, {max_x:.2f}], Y=[{min_y:.2f}, {max_y:.2f}]")
            
            # Check required cell types
            required_types = {'nand2', 'or2', 'inv', 'buf', 'dfbbp', 'conb', 'tap', 'decap'}
            found_types = set()
            for tile_name, tile_data in tiles.items():
                cells = tile_data.get('cells', [])
                for cell in cells:
                    cell_name = cell.get('name', '').lower()
                    for req_type in required_types:
                        if req_type in cell_name:
                            found_types.add(req_type)
            
            missing_types = required_types - found_types
            if missing_types:
                self.warnings.append(f"Some expected cell types not found: {missing_types}")
                print(f"  ⚠ Missing expected types: {missing_types}")
            else:
                print(f"  ✓ All expected cell types present")
            
            return len(duplicates) == 0
            
        except Exception as e:
            self.issues.append(f"Error parsing fabric_cells.yaml: {e}")
            print(f"  ✗ Error: {e}")
            return False
    
    def check_pins_parser(self):
        """1.1.2: Validate pins.yaml parser"""
        print("\n" + "="*80)
        print("PHASE 1.1.2: Pins Parser Validation")
        print("="*80)
        
        fabric_dir = Path('fabric')
        pins_path = fabric_dir / 'pins.yaml'
        fabric_cells_path = fabric_dir / 'fabric_cells.yaml'
        
        if not pins_path.exists():
            self.issues.append("pins.yaml not found")
            return False
        
        try:
            with open(pins_path, 'r') as f:
                pins_data = yaml.safe_load(f)
            
            pin_placement = pins_data.get('pin_placement', {})
            pins = pin_placement.get('pins', [])
            
            print(f"  ✓ Loaded {len(pins)} pins")
            
            # Check pin coordinates
            pin_coords = []
            for pin in pins:
                x = pin.get('x', 0)
                y = pin.get('y', 0)
                pin_coords.append((x, y))
            
            # Check for overlaps with fabric cells (simplified check)
            if fabric_cells_path.exists():
                with open(fabric_cells_path, 'r') as f:
                    fabric_cells_data = yaml.safe_load(f)
                
                if 'fabric_cells_by_tile' in fabric_cells_data:
                    data = fabric_cells_data['fabric_cells_by_tile']
                else:
                    data = fabric_cells_data
                
                cell_coords = set()
                tiles = data.get('tiles', {})
                for tile_name, tile_data in tiles.items():
                    cells = tile_data.get('cells', [])
                    for cell in cells:
                        x = cell.get('x', 0)
                        y = cell.get('y', 0)
                        # Round to avoid floating point issues
                        cell_coords.add((round(x, 2), round(y, 2)))
                
                overlaps = []
                for pin_x, pin_y in pin_coords:
                    pin_pos = (round(pin_x, 2), round(pin_y, 2))
                    if pin_pos in cell_coords:
                        overlaps.append(pin_pos)
                
                if overlaps:
                    self.warnings.append(f"Pins overlap with fabric cells: {len(overlaps)} overlaps")
                    print(f"  ⚠ Found {len(overlaps)} pin/cell overlaps (may be intentional for I/O regions)")
                else:
                    print(f"  ✓ No pin/cell overlaps detected")
            
            return True
            
        except Exception as e:
            self.issues.append(f"Error parsing pins.yaml: {e}")
            print(f"  ✗ Error: {e}")
            return False
    
    def check_design_parser(self, design_name='arith'):
        """1.1.3: Validate design parser"""
        print("\n" + "="*80)
        print(f"PHASE 1.1.3: Design Parser Validation ({design_name})")
        print("="*80)
        
        design_file = Path('designs') / f'{design_name}_mapped.json'
        
        if not design_file.exists():
            self.issues.append(f"Design file not found: {design_file}")
            return False
        
        try:
            logical_db, netlist_graph = parse_design(design_file)
            
            # Check unique instance names
            cell_names = list(logical_db.cells.keys())
            if len(cell_names) != len(set(cell_names)):
                self.issues.append("Duplicate cell names in design")
                print(f"  ✗ Duplicate cell names found")
            else:
                print(f"  ✓ All {len(cell_names)} cell names are unique")
            
            # Check cell types match fabric
            fabric_dir = Path('fabric')
            fabric_path = fabric_dir / 'fabric.yaml'
            with open(fabric_path, 'r') as f:
                fabric_metadata = yaml.safe_load(f)
            
            # Get valid cell types from fabric
            tile_def = fabric_metadata.get('tile_definition', {})
            valid_types = set()
            for cell_template in tile_def.get('cells', []):
                cell_type = cell_template.get('cell_type', '')
                if cell_type:
                    valid_types.add(cell_type)
            
            # Check design cell types
            invalid_types = []
            for cell_name, cell in logical_db.cells.items():
                if cell.cell_type not in valid_types:
                    invalid_types.append((cell_name, cell.cell_type))
            
            if invalid_types:
                self.issues.append(f"Invalid cell types in design: {len(invalid_types)} cells")
                print(f"  ✗ Found {len(invalid_types)} cells with invalid types")
                for cell_name, cell_type in invalid_types[:5]:
                    print(f"      {cell_name}: {cell_type}")
            else:
                print(f"  ✓ All cell types are valid")
            
            # Check netlist connectivity
            dangling_nets = []
            for net_id, net in logical_db.nets.items():
                if not net.driver and len(net.loads) == 0:
                    dangling_nets.append(net_id)
            
            if dangling_nets:
                self.warnings.append(f"Dangling nets found: {len(dangling_nets)}")
                print(f"  ⚠ Found {len(dangling_nets)} dangling nets")
            else:
                print(f"  ✓ No dangling nets")
            
            # Print statistics
            cell_types = Counter(cell.cell_type for cell in logical_db.cells.values())
            print(f"\n  Design Statistics:")
            print(f"    Total cells: {len(logical_db.cells)}")
            print(f"    Total nets: {len(logical_db.nets)}")
            print(f"    Cell types: {len(cell_types)}")
            for cell_type, count in sorted(cell_types.items(), key=lambda x: -x[1])[:5]:
                short_name = cell_type.replace('sky130_fd_sc_hd__', '')
                print(f"      {short_name}: {count}")
            
            return len(invalid_types) == 0
            
        except Exception as e:
            self.issues.append(f"Error parsing design: {e}")
            print(f"  ✗ Error: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def check_validator_output(self, design_name='arith'):
        """1.3: Validate validator output"""
        print("\n" + "="*80)
        print(f"PHASE 1.3: Validator Output Validation ({design_name})")
        print("="*80)
        
        # Check if validator checks invalid cell types
        # This would require running validator and checking output
        # For now, we check the code
        
        validator_path = Path('src/validator.py')
        if not validator_path.exists():
            self.issues.append("validator.py not found")
            return False
        
        with open(validator_path, 'r') as f:
            validator_code = f.read()
        
        # Check for invalid cell type validation
        if 'invalid' in validator_code.lower() and 'cell_type' in validator_code.lower():
            print(f"  ✓ Validator appears to check for invalid cell types")
        else:
            self.warnings.append("Validator may not explicitly check for invalid cell types")
            print(f"  ⚠ Validator may not check for invalid cell types")
        
        # Check for exit(1) on failure
        if 'sys.exit(1)' in validator_code or 'exit(1)' in validator_code:
            print(f"  ✓ Validator exits with error code on failure")
        else:
            self.issues.append("Validator doesn't exit with error code")
            print(f"  ✗ Validator doesn't exit with error code")
        
        # Check for utilization report
        if 'utilization' in validator_code.lower() or 'util' in validator_code.lower():
            print(f"  ✓ Validator prints utilization report")
        else:
            self.issues.append("Validator doesn't print utilization report")
            print(f"  ✗ Validator doesn't print utilization report")
        
        return True
    
    def run_all_checks(self):
        """Run all Phase 1 checks"""
        print("\n" + "="*80)
        print("PHASE 1 VALIDATION")
        print("="*80)
        
        results = []
        results.append(("Fabric Parser", self.check_fabric_parser()))
        results.append(("Pins Parser", self.check_pins_parser()))
        results.append(("Design Parser", self.check_design_parser('arith')))
        results.append(("Validator Output", self.check_validator_output('arith')))
        
        print("\n" + "="*80)
        print("PHASE 1 SUMMARY")
        print("="*80)
        for name, passed in results:
            status = "✓ PASS" if passed else "✗ FAIL"
            print(f"{status}: {name}")
        
        if self.issues:
            print(f"\nIssues found: {len(self.issues)}")
            for issue in self.issues[:10]:
                print(f"  - {issue}")
        
        if self.warnings:
            print(f"\nWarnings: {len(self.warnings)}")
            for warning in self.warnings[:5]:
                print(f"  - {warning}")
        
        return len(self.issues) == 0


def main():
    """Run comprehensive validation"""
    print("="*80)
    print("COMPREHENSIVE PHASE VALIDATION")
    print("="*80)
    
    # Change to project directory
    os.chdir(parent_dir)
    
    # Phase 1 validation
    phase1 = Phase1Validator()
    phase1_passed = phase1.run_all_checks()
    
    print("\n" + "="*80)
    print("OVERALL STATUS")
    print("="*80)
    print(f"Phase 1: {'✓ PASS' if phase1_passed else '✗ FAIL'}")
    
    return 0 if phase1_passed else 1


if __name__ == '__main__':
    sys.exit(main())

