#!/usr/bin/env python3
"""
Placement Validator

Validates both greedy placer and simulated annealing placements to ensure:
1. No two cells are placed on the same slot (no overlaps)
2. All positions are valid fabric slot positions
3. All cells are placed
4. Cell types match slot types (for placer format)
5. No placement violations

Usage:
    python validate_placement.py <design_name> [placement_type]
    
    placement_type: 'placer' or 'sa' (default: 'placer')
    
Examples:
    python validate_placement.py z80 placer
    python validate_placement.py z80 sa
"""

import sys
import os
import json
from pathlib import Path
from typing import Dict, List, Tuple, Set, Any, Optional
import yaml

# Setup paths
parent_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, parent_dir)

# Import placer functions for loading fabric data
from src.placer import load_yaml, load_fabric_slots, load_pin_positions
from parse_design import parse_design


class PlacementValidator:
    """Validates placement files for correctness."""
    
    def __init__(self, design_name: str):
        self.design_name = design_name
        self.violations = []
        self.warnings = []
        
        # Load fabric data
        self._load_fabric_data()
        
        # Load design data
        self._load_design_data()
        
        # Build slot position lookup
        self._build_slot_lookup()
    
    def _load_fabric_data(self):
        """Load fabric metadata and slots."""
        fabric_dir = Path(parent_dir) / 'fabric'
        fabric_path = fabric_dir / 'fabric.yaml'
        fabric_cells_path = fabric_dir / 'fabric_cells.yaml'
        
        fabric_data = load_yaml(fabric_path)
        fabric_cells_data = load_yaml(fabric_cells_path)
        
        self.fabric_metadata = fabric_data
        self.slots_by_type = load_fabric_slots(fabric_cells_data, fabric_data)
        
        # Get all slots (flattened)
        self.all_slots = []
        for slots in self.slots_by_type.values():
            self.all_slots.extend(slots)
    
    def _load_design_data(self):
        """Load design to get expected cells."""
        design_file = Path(parent_dir) / 'designs' / f'{self.design_name}_mapped.json'
        self.logical_db, _ = parse_design(design_file)
        self.expected_cells = set(self.logical_db.cells.keys())
    
    def _build_slot_lookup(self):
        """Build lookup structures for fast validation."""
        # Initialize defaults (for fast mode where slots aren't loaded)
        self.slot_by_name = {}
        self.slots_by_position = {}
        self.valid_positions = set()
        self.valid_types_by_position = {}
        
        # Only build lookups if we have slot data
        if not self.all_slots:
            return
        
        # Map slot_name -> slot info
        self.slot_by_name = {slot['name']: slot for slot in self.all_slots}
        
        # Map (x, y) -> list of slot names at that position
        for slot in self.all_slots:
            pos = (slot['x'], slot['y'])
            if pos not in self.slots_by_position:
                self.slots_by_position[pos] = []
            self.slots_by_position[pos].append(slot['name'])
        
        # Set of all valid positions
        self.valid_positions = set(self.slots_by_position.keys())
        
        # Map (x, y) -> set of valid cell_types at that position
        # This is needed for SA validation to check type compatibility
        for pos, slot_names in self.slots_by_position.items():
            valid_types = set()
            for slot_name in slot_names:
                if slot_name in self.slot_by_name:
                    slot_type = self.slot_by_name[slot_name].get('cell_type')
                    if slot_type:
                        valid_types.add(slot_type)
            if valid_types:
                self.valid_types_by_position[pos] = valid_types
    
    def validate_placer_placement(self, placement: Dict[str, Dict[str, Any]]) -> bool:
        """
        Validate greedy placer placement format.
        Format: {cell_name: {slot_name, x, y, cell_type}}
        """
        print(f"\n{'='*80}")
        print(f"VALIDATING PLACER PLACEMENT: {self.design_name}")
        print(f"{'='*80}")
        
        self.violations = []
        self.warnings = []
        
        # Check 1: All cells are placed
        placed_cells = set(placement.keys())
        missing_cells = self.expected_cells - placed_cells
        if missing_cells:
            self.violations.append(f"Missing {len(missing_cells)} cells: {list(missing_cells)[:5]}...")
        
        extra_cells = placed_cells - self.expected_cells
        if extra_cells:
            self.warnings.append(f"Extra {len(extra_cells)} cells in placement: {list(extra_cells)[:5]}...")
        
        # Check 2: No slot overlaps (same slot_name used by multiple cells)
        slot_usage = {}  # slot_name -> list of cells using it
        for cell_name, cell_info in placement.items():
            slot_name = cell_info.get('slot_name')
            if not slot_name:
                self.violations.append(f"Cell {cell_name} missing slot_name")
                continue
            
            if slot_name not in slot_usage:
                slot_usage[slot_name] = []
            slot_usage[slot_name].append(cell_name)
        
        # Find overlapping slots
        overlaps = {slot: cells for slot, cells in slot_usage.items() if len(cells) > 1}
        if overlaps:
            for slot_name, cells in overlaps.items():
                self.violations.append(
                    f"Slot {slot_name} has {len(cells)} cells: {cells[:3]}..."
                )
        
        # Check 3: Slot names are valid
        for cell_name, cell_info in placement.items():
            slot_name = cell_info.get('slot_name')
            if slot_name and slot_name not in self.slot_by_name:
                self.violations.append(f"Cell {cell_name} uses invalid slot: {slot_name}")
        
        # Check 4: Positions match slot positions
        for cell_name, cell_info in placement.items():
            slot_name = cell_info.get('slot_name')
            if not slot_name or slot_name not in self.slot_by_name:
                continue
            
            expected_slot = self.slot_by_name[slot_name]
            cell_x = cell_info.get('x')
            cell_y = cell_info.get('y')
            
            if cell_x is None or cell_y is None:
                self.violations.append(f"Cell {cell_name} missing x or y coordinates")
                continue
            
            # Check if position matches slot position (allow small floating point differences)
            slot_x = expected_slot['x']
            slot_y = expected_slot['y']
            if abs(cell_x - slot_x) > 0.01 or abs(cell_y - slot_y) > 0.01:
                self.violations.append(
                    f"Cell {cell_name} position ({cell_x}, {cell_y}) doesn't match "
                    f"slot {slot_name} position ({slot_x}, {slot_y})"
                )
        
        # Check 5: Cell types match slot types
        for cell_name, cell_info in placement.items():
            slot_name = cell_info.get('slot_name')
            if not slot_name or slot_name not in self.slot_by_name:
                continue
            
            expected_slot = self.slot_by_name[slot_name]
            cell_type = cell_info.get('cell_type')
            slot_type = expected_slot.get('cell_type')
            
            if cell_type and slot_type and cell_type != slot_type:
                self.violations.append(
                    f"Cell {cell_name} type {cell_type} doesn't match "
                    f"slot {slot_name} type {slot_type}"
                )
        
        # Check 6: Positions are valid fabric positions
        for cell_name, cell_info in placement.items():
            cell_x = cell_info.get('x')
            cell_y = cell_info.get('y')
            
            if cell_x is None or cell_y is None:
                continue
            
            pos = (cell_x, cell_y)
            if pos not in self.valid_positions:
                self.warnings.append(
                    f"Cell {cell_name} at ({cell_x}, {cell_y}) is not a valid fabric slot position"
                )
        
        return self._report_results()
    
    def validate_sa_placement(self, placement: Dict[str, Any]) -> bool:
        """
        Validate simulated annealing placement format.
        Format: {cell_name: (x, y)} or {cell_name: {'x': x, 'y': y}}
        """
        print(f"\n{'='*80}")
        print(f"VALIDATING SA PLACEMENT: {self.design_name}")
        print(f"{'='*80}")
        
        self.violations = []
        self.warnings = []
        
        # Normalize placement format
        normalized_placement = {}
        for cell_name, pos in placement.items():
            if isinstance(pos, tuple):
                normalized_placement[cell_name] = {'x': pos[0], 'y': pos[1]}
            elif isinstance(pos, dict):
                normalized_placement[cell_name] = {'x': pos.get('x'), 'y': pos.get('y')}
            else:
                self.violations.append(f"Cell {cell_name} has invalid position format: {pos}")
        
        placement = normalized_placement
        
        # Check 1: All cells are placed
        placed_cells = set(placement.keys())
        missing_cells = self.expected_cells - placed_cells
        if missing_cells:
            self.violations.append(f"Missing {len(missing_cells)} cells: {list(missing_cells)[:5]}...")
        
        extra_cells = placed_cells - self.expected_cells
        if extra_cells:
            self.warnings.append(f"Extra {len(extra_cells)} cells in placement: {list(extra_cells)[:5]}...")
        
        # Check 2: No position overlaps (same (x,y) used by multiple cells)
        position_usage = {}  # (x, y) -> list of cells at that position
        for cell_name, pos_info in placement.items():
            x = pos_info.get('x')
            y = pos_info.get('y')
            
            if x is None or y is None:
                self.violations.append(f"Cell {cell_name} missing x or y coordinates")
                continue
            
            pos = (x, y)
            if pos not in position_usage:
                position_usage[pos] = []
            position_usage[pos].append(cell_name)
        
        # Find overlapping positions
        overlaps = {pos: cells for pos, cells in position_usage.items() if len(cells) > 1}
        if overlaps:
            for pos, cells in overlaps.items():
                self.violations.append(
                    f"Position {pos} has {len(cells)} cells: {cells[:3]}..."
                )
        
        # Check 3: Positions are valid fabric slot positions
        invalid_positions = []
        for cell_name, pos_info in placement.items():
            x = pos_info.get('x')
            y = pos_info.get('y')
            
            if x is None or y is None:
                continue
            
            pos = (x, y)
            if pos not in self.valid_positions:
                invalid_positions.append((cell_name, pos))
        
        if invalid_positions:
            # Group by position for cleaner reporting
            pos_groups = {}
            for cell_name, pos in invalid_positions:
                if pos not in pos_groups:
                    pos_groups[pos] = []
                pos_groups[pos].append(cell_name)
            
            for pos, cells in list(pos_groups.items())[:10]:  # Report first 10
                self.violations.append(
                    f"Position {pos} is not a valid fabric slot (cells: {cells[:3]}...)"
                )
            
            if len(pos_groups) > 10:
                self.violations.append(f"... and {len(pos_groups) - 10} more invalid positions")
        
        # Check 4: Cell types match slot types at their positions
        # This ensures SA didn't swap incompatible cell types
        if hasattr(self, 'valid_types_by_position') and self.valid_types_by_position:
            type_violations = []
            for cell_name, pos_info in placement.items():
                x = pos_info.get('x')
                y = pos_info.get('y')
                
                if x is None or y is None:
                    continue
                
                pos = (x, y)
                
                # Get cell type from design
                if cell_name in self.logical_db.cells:
                    cell_obj = self.logical_db.cells[cell_name]
                    cell_type = getattr(cell_obj, 'cell_type', '')
                    
                    # Check if this position has valid types defined
                    if pos in self.valid_types_by_position:
                        valid_types = self.valid_types_by_position[pos]
                        
                        # If cell has a type, it must match one of the valid slot types
                        if cell_type and valid_types and cell_type not in valid_types:
                            type_violations.append(
                                (cell_name, cell_type, pos, valid_types)
                            )
            
            if type_violations:
                # Report first 10 type violations
                for cell_name, cell_type, pos, valid_types in type_violations[:10]:
                    valid_types_str = ', '.join(sorted(valid_types)[:3])
                    if len(valid_types) > 3:
                        valid_types_str += f" (and {len(valid_types) - 3} more)"
                    self.violations.append(
                        f"Cell {cell_name} (type: {cell_type}) at position {pos} "
                        f"is incompatible with slot types: {valid_types_str}"
                    )
                
                if len(type_violations) > 10:
                    self.violations.append(
                        f"... and {len(type_violations) - 10} more type mismatches"
                    )
        
        return self._report_results()
    
    def _report_results(self) -> bool:
        """Report validation results and return True if valid."""
        print(f"\nValidation Results:")
        print(f"  Expected cells: {len(self.expected_cells)}")
        print(f"  Valid fabric slots: {len(self.all_slots)}")
        print(f"  Valid positions: {len(self.valid_positions)}")
        
        if self.violations:
            print(f"\n❌ VIOLATIONS FOUND ({len(self.violations)}):")
            for i, violation in enumerate(self.violations, 1):
                print(f"  {i}. {violation}")
            print()
            return False
        else:
            print(f"\n✅ NO VIOLATIONS FOUND")
        
        if self.warnings:
            print(f"\n⚠️  WARNINGS ({len(self.warnings)}):")
            for i, warning in enumerate(self.warnings, 1):
                print(f"  {i}. {warning}")
            print()
        
        return True


def load_placer_placement(design_name: str) -> Dict[str, Dict[str, Any]]:
    """Load placement from placer.py (in-memory format)."""
    # Import placer and run it to get placement
    import sys
    original_argv = sys.argv
    sys.argv = ['placer.py', design_name]
    
    # Change to parent directory
    original_cwd = os.getcwd()
    os.chdir(parent_dir)
    
    try:
        # Add src directory to path
        src_path = Path(parent_dir) / 'src'
        if str(src_path) not in sys.path:
            sys.path.insert(0, str(src_path))
        
        import placer
        placer.main()
        
        # The placer sets a global variable 'arith_map' (hardcoded name)
        # This is a limitation of the current placer implementation
        if hasattr(placer, 'arith_map'):
            placement = placer.arith_map
        else:
            raise RuntimeError(
                "Could not find placement in placer module. "
                "Placer should set 'arith_map' global variable."
            )
    finally:
        sys.argv = original_argv
        os.chdir(original_cwd)
    
    return placement


def load_sa_placement(design_name: str) -> Dict[str, Any]:
    """Load placement from simulated annealing JSON file."""
    placement_file = Path(parent_dir) / 'build' / design_name / f'{design_name}_simulated_annealing_placement.json'
    
    if not placement_file.exists():
        raise FileNotFoundError(f"SA placement file not found: {placement_file}")
    
    with open(placement_file, 'r') as f:
        data = json.load(f)
    
    return data.get('placement', {})


def main():
    if len(sys.argv) < 2:
        print("Usage: python validate_placement.py <design_name> [placement_type]")
        print("  placement_type: 'placer' or 'sa' (default: 'placer')")
        sys.exit(1)
    
    design_name = sys.argv[1]
    placement_type = sys.argv[2] if len(sys.argv) > 2 else 'placer'
    
    if placement_type not in ['placer', 'sa']:
        print(f"Error: placement_type must be 'placer' or 'sa', got '{placement_type}'")
        sys.exit(1)
    
    try:
        validator = PlacementValidator(design_name)
        
        if placement_type == 'placer':
            print("Loading placer placement...")
            placement = load_placer_placement(design_name)
            is_valid = validator.validate_placer_placement(placement)
        else:  # 'sa'
            print("Loading SA placement...")
            placement = load_sa_placement(design_name)
            is_valid = validator.validate_sa_placement(placement)
        
        if is_valid:
            print(f"\n{'='*80}")
            print("✅ PLACEMENT VALIDATION PASSED")
            print(f"{'='*80}")
            sys.exit(0)
        else:
            print(f"\n{'='*80}")
            print("❌ PLACEMENT VALIDATION FAILED")
            print(f"{'='*80}")
            sys.exit(1)
    
    except Exception as e:
        print(f"\nError during validation: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == '__main__':
    main()

