#!/usr/bin/env python3
"""
Phase 3: ECO Generator - Clock Tree Synthesis (CTS) & Power-Down Tie-Off

This script:
1. Implements H-Tree CTS algorithm to build a balanced clock tree
2. Finds all placed DFFs (sinks) and unused buffers/inverters
3. Updates placement.map with CTS buffer assignments
4. Generates power-down ECO by tying off unused logic inputs
5. Outputs [design_name]_final.v with complete netlist including CTS

Usage: python eco_generator.py <design_name>
Example: python eco_generator.py 6502
"""

import sys
import os
import json
import math
from pathlib import Path
from typing import Dict, List, Tuple, Set, Any, Optional
import yaml

# Setup paths to import from parent directory
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, parent_dir)

from parse_design import (
    parse_design,
    LogicalDb,
    get_cell_input_port_to_nets,
    get_cell_output_port_to_nets
)


class EcoReporter:
    """
    Captures and reports ECO actions in a detailed format.
    """
    def __init__(self, design_name: str):
        self.design_name = design_name
        self.dead_instance_records = []
        self.tie_off_records = []
        self.unused_instances_count = 0
        
    def log_dead_removal(self, cell_name: str, cell_obj: Any, original_drivers: List[str]):
        """
        Log the removal of a dead logic instance.
        """
        # Reconstruct logical DB entry format
        db_entry = {
            "attrs": {
                "is_buffer": "buf" in cell_obj.cell_type or "inv" in cell_obj.cell_type,
                "is_seq": "dff" in cell_obj.cell_type
            },
            "params": {},
            "pins": cell_obj.connections,
            "type": cell_obj.cell_type
        }
        
        self.dead_instance_records.append({
            "instance": cell_name,
            "db_entry": db_entry,
            "original_drivers": original_drivers
        })
        self.unused_instances_count += 1
        
    def log_tie_off(self, cell_name: str, port_name: str, conb_slot: str, tie_value: str = 'LO', net_id: Any = None):
        """
        Log a tie-off action.
        """
        self.tie_off_records.append({
            "cell_name": cell_name,
            "port_name": port_name,
            "conb_slot": conb_slot,
            "tie_value": tie_value,
            "net_id": net_id
        })

    def generate_report(self, output_path: Path):
        """
        Generate the report file.
        """
        with open(output_path, 'w') as f:
            f.write(f"[ECO REPORT] Design: {self.design_name}\n")
            f.write(f"[ECO REPORT] Number of ECO-unused instances: {self.unused_instances_count}\n")
            f.write(f"[ECO REPORT] Number of tied-off inputs: {len(self.tie_off_records)}\n\n")
            
            # Report dead instances
            if self.dead_instance_records:
                f.write("=== DEAD LOGIC REMOVAL ===\n\n")
                for record in self.dead_instance_records:
                    f.write("=" * 80 + "\n")
                    f.write(f"Instance: {record['instance']}\n")
                    f.write("  [Logical DB entry]\n")
                    f.write(json.dumps(record['db_entry'], indent=4) + "\n\n")
                    
                    f.write("  [Netlist graph connectivity]\n")
                    f.write("    Original fanout (inst -> sinks): []\n") # Dead logic has no load (or only dead loads)
                    f.write("    New fanout      (inst -> sinks): []\n")
                    f.write(f"    Original drivers (-> inst):      {record['original_drivers']}\n")
                    f.write("    New drivers      (-> inst):      []\n")
                    f.write("    ECO action: Instance removed from design (dead logic).\n\n")

            # Report tie-offs
            if self.tie_off_records:
                f.write("=== INPUT TIE-OFFS ===\n\n")
                for record in self.tie_off_records:
                    f.write("=" * 80 + "\n")
                    f.write(f"Instance: {record['cell_name']}\n")
                    f.write(f"  Port: {record['port_name']}\n")
                    f.write("  [Netlist graph connectivity]\n")
                    f.write(f"    Original driver: None (Floating input)\n")
                    f.write(f"    New driver:      {record['conb_slot']} (tie-{record['tie_value'].lower()})\n")
                    f.write(f"    ECO action: Input port '{record['port_name']}' tied to '{record['conb_slot']}' ({record['tie_value']}).\n\n")

def get_cell_drivers(cell_name: str, logical_db: LogicalDb) -> List[str]:
    """
    Helper to find the drivers of a cell's inputs.
    """
    drivers = []
    cell = logical_db.cells.get(cell_name)
    if not cell:
        return []
        
    input_ports = get_cell_input_port_to_nets(cell_name, logical_db)
    for port, net_ids in input_ports.items():
        for net_id in net_ids:
            net = logical_db.nets.get(net_id)
            if net and net.driver:
                drivers.append(net.driver[0])
    return drivers


def load_yaml(file_path: Path) -> Dict[str, Any]:
    """Load a YAML file"""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f)
    except FileNotFoundError:
        print(f"Error: Can't find {file_path}", file=sys.stderr)
        sys.exit(1)
    except yaml.YAMLError as e:
        print(f"Error: Problem reading {file_path}: {e}", file=sys.stderr)
        sys.exit(1)


def load_placement(placement_file: Path) -> Dict[str, Dict[str, Any]]:
    """Load placement from JSON file or plain text .map file"""
    if not placement_file.exists():
        print(f"Error: Placement file not found: {placement_file}", file=sys.stderr)
        sys.exit(1)
    
    # Check if it's a plain text .map file (format: logical -> physical)
    if placement_file.suffix == '.map':
        # Try to read as plain text first
        try:
            with open(placement_file, 'r') as f:
                first_line = f.readline().strip()
                if first_line.startswith('#') or '->' in first_line:
                    # Plain text .map format
                    return load_placement_map_text(placement_file)
        except:
            pass
    
    # Try JSON format
    try:
        with open(placement_file, 'r') as f:
            data = json.load(f)
    except json.JSONDecodeError:
        # Not JSON, try plain text
        return load_placement_map_text(placement_file)
    
    # Handle different JSON placement file formats
    if 'placement' in data:
        # Format from placer.py: {placement: {...}}
        placement = data['placement']
    elif 'metadata' in data and 'placement' in data:
        # Format from SA: {metadata: {...}, placement: {...}}
        placement = data['placement']
    elif isinstance(data, dict):
        # Check if it's a direct placement dict
        first_val = next(iter(data.values())) if data else {}
        if isinstance(first_val, dict) and ('x' in first_val or 'slot_name' in first_val):
            # Format: {cell_name: {x, y, slot_name, ...}}
            placement = data
        else:
            print(f"Error: Unknown placement file format", file=sys.stderr)
            sys.exit(1)
    else:
        print(f"Error: Unknown placement file format", file=sys.stderr)
        sys.exit(1)
    
    # Convert SA format (x, y tuples) to placer format (dict with x, y, slot_name)
    converted_placement = {}
    for cell_name, place_info in placement.items():
        if isinstance(place_info, tuple) and len(place_info) == 2:
            # SA format: (x, y)
            converted_placement[cell_name] = {
                'x': place_info[0],
                'y': place_info[1],
                'slot_name': cell_name,  # Use cell name as slot name for SA
                'cell_type': None  # Will be filled from logical_db
            }
        elif isinstance(place_info, dict):
            # Already in correct format
            converted_placement[cell_name] = place_info
        else:
            print(f"Warning: Unknown placement format for {cell_name}: {place_info}")
    
    return converted_placement


def load_placement_map_text(map_file: Path) -> Dict[str, Dict[str, Any]]:
    """
    Load placement from plain text .map file format: logical_instance_name -> physical_slot_name
    
    This function needs to reconstruct placement info from slot names by looking up
    slot coordinates from fabric data. For now, it loads from JSON if available,
    otherwise returns minimal placement info.
    """
    placement = {}
    
    # Load fabric data to get slot positions
    fabric_dir = Path('fabric')
    fabric_cells_path = fabric_dir / 'fabric_cells.yaml'
    
    slot_positions = {}
    if fabric_cells_path.exists():
        try:
            fabric_cells_data = load_yaml(fabric_cells_path)
            if 'fabric_cells_by_tile' in fabric_cells_data:
                data = fabric_cells_data['fabric_cells_by_tile']
            else:
                data = fabric_cells_data
            
            tiles = data.get('tiles', {})
            for tile_name, tile_data in tiles.items():
                cells = tile_data.get('cells', [])
                for cell in cells:
                    cell_name = cell.get('name', '')
                    x = cell.get('x', 0.0)
                    y = cell.get('y', 0.0)
                    slot_positions[cell_name] = (x, y)
        except Exception as e:
            print(f"Warning: Could not load fabric slot positions: {e}")
    
    # Read .map file
    with open(map_file, 'r') as f:
        for line in f:
            line = line.strip()
            # Skip comments and empty lines
            if not line or line.startswith('#'):
                continue
            
            # Parse: logical_name -> physical_slot_name
            if '->' in line:
                parts = line.split('->', 1)
                if len(parts) == 2:
                    logical_name = parts[0].strip()
                    physical_slot = parts[1].strip()
                    
                    # Get position from fabric data if available
                    x, y = slot_positions.get(physical_slot, (0.0, 0.0))
                    
                    placement[logical_name] = {
                        'slot_name': physical_slot,
                        'x': x,
                        'y': y,
                        'cell_type': None  # Will be filled from logical_db
                    }
    
    return placement


def find_dff_sinks(logical_db: LogicalDb, placement: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Find all placed DFF cells (sinks) that need clock.
    
    Returns: List of {cell_name, x, y, clk_net_id} for each DFF
    """
    dff_sinks = []
    dff_type = 'sky130_fd_sc_hd__dfbbp_1'
    
    for cell_name, cell in logical_db.cells.items():
        if cell.cell_type == dff_type and cell_name in placement:
            # Get CLK port net
            connections = cell.connections
            clk_nets = connections.get('CLK', [])
            
            if clk_nets:
                place_info = placement[cell_name]
                dff_sinks.append({
                    'cell_name': cell_name,
                    'x': place_info['x'],
                    'y': place_info['y'],
                    'clk_net_id': clk_nets[0]  # Use first CLK net
                })
    
    return dff_sinks


def get_tie_value(cell_type: str) -> str:
    """
    Determine if input should be tied HI or LO based on cell logic.
    Returns 'HI' or 'LO'.
    """
    ct = cell_type.lower()
    # AND/NAND: unused inputs tied high to enable other inputs
    if 'nand' in ct or 'and' in ct:
        return 'HI'
    # OR/NOR: unused inputs tied low to enable other inputs
    if 'nor' in ct or 'or' in ct:
        return 'LO'
    # Default (buffers, inverters, etc): tie low
    return 'LO'


def find_unused_buffers(fabric_cells_data: Dict[str, Any],
                        fabric_metadata: Dict[str, Any],
                        placement: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Find all unused buffer and inverter cells in the fabric.
    
    Returns: List of {slot_name, x, y, cell_type} for unused buffers/inverters
    """
    # Handle nested YAML structure
    if 'fabric_cells_by_tile' in fabric_cells_data:
        data = fabric_cells_data['fabric_cells_by_tile']
    else:
        data = fabric_cells_data
    
    tiles = data.get('tiles', {})
    tile_definition = fabric_metadata.get('tile_definition', {})
    
    # Build template to cell type map
    template_map = {}
    for cell_template in tile_definition.get('cells', []):
        template_name = cell_template.get('template_name', '')
        cell_type = cell_template.get('cell_type', '')
        if template_name and cell_type:
            template_map[template_name] = cell_type
    
    # Get set of used slot names
    used_slots = {place_info.get('slot_name') for place_info in placement.values()}
    
    # Buffer/inverter types we can use for CTS
    buffer_types = {
        'sky130_fd_sc_hd__clkbuf_4',
        'sky130_fd_sc_hd__clkinv_2'
    }
    
    unused_buffers = []
    
    for tile_name, tile_data in tiles.items():
        cells = tile_data.get('cells', [])
        for cell in cells:
            cell_name = cell.get('name', '')
            
            # Skip if already used
            if cell_name in used_slots:
                continue
            
            # Extract template name
            if '__' in cell_name:
                template_name = cell_name.split('__', 1)[1]
            else:
                template_name = cell_name
            
            # Get cell type
            cell_type = template_map.get(template_name, '')
            
            # Check if it's a buffer/inverter we can use
            if cell_type in buffer_types:
                unused_buffers.append({
                    'slot_name': cell_name,
                    'x': cell.get('x', 0.0),
                    'y': cell.get('y', 0.0),
                    'cell_type': cell_type
                })
    
    return unused_buffers


def find_unused_conbs(fabric_cells_data: Dict[str, Any],
                      fabric_metadata: Dict[str, Any],
                      placement: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Find all unused conb_1 cells for tie-low.
    
    Returns: List of {slot_name, x, y}
    """
    # Handle nested YAML structure
    if 'fabric_cells_by_tile' in fabric_cells_data:
        data = fabric_cells_data['fabric_cells_by_tile']
    else:
        data = fabric_cells_data
    
    tiles = data.get('tiles', {})
    tile_definition = fabric_metadata.get('tile_definition', {})
    
    # Build template to cell type map
    template_map = {}
    for cell_template in tile_definition.get('cells', []):
        template_name = cell_template.get('template_name', '')
        cell_type = cell_template.get('cell_type', '')
        if template_name and cell_type:
            template_map[template_name] = cell_type
    
    # Get set of used slot names
    used_slots = {place_info.get('slot_name') for place_info in placement.values()}
    
    unused_conbs = []
    
    # Find all unused conb_1s
    for tile_name, tile_data in tiles.items():
        cells = tile_data.get('cells', [])
        for cell in cells:
            cell_name = cell.get('name', '')
            
            if cell_name in used_slots:
                continue
            
            if '__' in cell_name:
                template_name = cell_name.split('__', 1)[1]
            else:
                template_name = cell_name
            
            cell_type = template_map.get(template_name, '')
            
            if 'conb' in cell_type:
                unused_conbs.append({
                    'slot_name': cell_name,
                    'x': cell.get('x', 0.0),
                    'y': cell.get('y', 0.0),
                    'cell_type': cell_type
                })
    
    return unused_conbs


def assign_tie_offs(unused_inputs: List[Dict[str, Any]],
                   available_conbs: List[Dict[str, Any]],
                   placement: Dict[str, Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Set[str]]:
    """
    Assign each unused input to the nearest available conb cell.
    
    Returns:
        - List of unused inputs with added 'conb_slot' and 'tie_value' fields
        - Set of used conb slot names
    """
    if not available_conbs:
        return unused_inputs, set()
        
    used_conbs = set()
    
    for input_info in unused_inputs:
        cell_name = input_info['cell_name']
        if cell_name not in placement:
            continue
            
        # Get target location
        target_x = placement[cell_name]['x']
        target_y = placement[cell_name]['y']
        
        # Find nearest conb
        nearest_conb = find_nearest_buffer(target_x, target_y, available_conbs)
        
        if nearest_conb:
            conb_slot = nearest_conb['slot_name']
            input_info['conb_slot'] = conb_slot
            
            # Determine tie value (HI/LO)
            tie_value = get_tie_value(input_info.get('cell_type', ''))
            input_info['tie_value'] = tie_value
            
            used_conbs.add(conb_slot)
            
    return unused_inputs, used_conbs


def calculate_center(positions: List[Tuple[float, float]]) -> Tuple[float, float]:
    """Calculate geometric center of positions"""
    if not positions:
        return (0.0, 0.0)
    
    avg_x = sum(p[0] for p in positions) / len(positions)
    avg_y = sum(p[1] for p in positions) / len(positions)
    return (avg_x, avg_y)


def find_nearest_buffer(target_x: float, target_y: float,
                       available_buffers: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Find nearest available buffer to target position"""
    if not available_buffers:
        return None
    
    min_dist = float('inf')
    nearest = None
    
    for buf in available_buffers:
        dx = buf['x'] - target_x
        dy = buf['y'] - target_y
        dist = math.sqrt(dx*dx + dy*dy)
        
        if dist < min_dist:
            min_dist = dist
            nearest = buf
    
    return nearest


def build_htree_cts(dff_sinks: List[Dict[str, Any]],
                    available_buffers: List[Dict[str, Any]],
                    clock_net_id: int) -> Dict[str, Any]:
    """
    Build H-Tree clock tree using recursive geometric partitioning.
    
    Returns: {
        'tree': tree structure,
        'buffer_assignments': {buffer_slot_name: {parent, children, level}},
        'used_buffers': list of used buffer slots
    }
    """
    if not dff_sinks:
        return {'tree': None, 'buffer_assignments': {}, 'used_buffers': []}
    
    # If only one sink, no buffer needed
    if len(dff_sinks) == 1:
        return {'tree': dff_sinks[0], 'buffer_assignments': {}, 'used_buffers': []}
    
    buffer_assignments = {}
    used_buffers = []
    
    def build_tree_recursive(sinks: List[Dict[str, Any]], level: int = 0) -> Dict[str, Any]:
        """Recursively build tree"""
        if len(sinks) == 1:
            return {'type': 'sink', 'sink': sinks[0]}
        
        # Calculate center of sinks
        positions = [(s['x'], s['y']) for s in sinks]
        center_x, center_y = calculate_center(positions)
        
        # Find nearest available buffer
        nearest_buf = find_nearest_buffer(center_x, center_y, available_buffers)
        
        if not nearest_buf:
            # No more buffers available, return as leaf
            if len(sinks) == 1:
                return {'type': 'sink', 'sink': sinks[0]}
            # Group sinks under a virtual node
            return {'type': 'group', 'sinks': sinks}
        
        # Claim this buffer
        buf_slot = nearest_buf['slot_name']
        available_buffers.remove(nearest_buf)
        used_buffers.append(buf_slot)
        
        # Partition sinks into two groups (H-tree style)
        # Sort by x-coordinate and split
        sorted_sinks = sorted(sinks, key=lambda s: s['x'])
        mid = len(sorted_sinks) // 2
        left_sinks = sorted_sinks[:mid]
        right_sinks = sorted_sinks[mid:]
        
        # Recursively build left and right subtrees
        left_tree = build_tree_recursive(left_sinks, level + 1) if left_sinks else None
        right_tree = build_tree_recursive(right_sinks, level + 1) if right_sinks else None
        
        # Store buffer assignment
        buffer_assignments[buf_slot] = {
            'x': nearest_buf['x'],
            'y': nearest_buf['y'],
            'cell_type': nearest_buf['cell_type'],
            'level': level,
            'children': [left_tree, right_tree] if left_tree and right_tree else []
        }
        
        return {
            'type': 'buffer',
            'buffer_slot': buf_slot,
            'x': nearest_buf['x'],
            'y': nearest_buf['y'],
            'left': left_tree,
            'right': right_tree
        }
    
    tree = build_tree_recursive(dff_sinks)
    
    return {
        'tree': tree,
        'buffer_assignments': buffer_assignments,
        'used_buffers': used_buffers
    }


def find_unused_inputs(logical_db: LogicalDb,
                       placement: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Find all unused logic cell inputs that need to be tied off.
    
    Returns: List of {cell_name, port_name, net_id} for unused inputs
    """
    unused_inputs = []
    
    # Logic cell types (exclude DFF, buffers, infrastructure)
    logic_types = {
        'sky130_fd_sc_hd__nand2_2',
        'sky130_fd_sc_hd__or2_2',
        'sky130_fd_sc_hd__and2_2',
        'sky130_fd_sc_hd__clkinv_2'  # Can be used as logic too
    }
    
    for cell_name, cell in logical_db.cells.items():
        if cell.cell_type not in logic_types:
            continue
        
        if cell_name not in placement:
            continue
        
        # Check each input port
        connections = cell.connections
        port_directions = getattr(cell, 'port_directions', {})
        
        # Get input ports from netlist structure
        input_ports = get_cell_input_port_to_nets(cell_name, logical_db)
        
        for port_name, net_ids in input_ports.items():
            # Check if port is connected (has a net with driver or loads)
            is_connected = False
            for net_id in net_ids:
                net = logical_db.nets.get(net_id)
                if net:
                    # Port is connected if net has driver or other loads
                    if net.driver or len(net.loads) > 1:
                        is_connected = True
                        break
            
            if not is_connected:
                # This input is floating - needs tie-off
                unused_inputs.append({
                    'cell_name': cell_name,
                    'port_name': port_name,
                    'net_id': net_ids[0] if net_ids else None,
                    'cell_type': cell.cell_type
                })
    
    return unused_inputs


def load_pins(pins_file: Path) -> Dict[str, str]:
    """
    Load pin definitions and return map of pin_name -> direction.
    """
    if not pins_file.exists():
        print(f"Error: Pins file not found: {pins_file}", file=sys.stderr)
        return {}
        
    try:
        data = load_yaml(pins_file)
        pins_map = {}
        if 'pin_placement' in data and 'pins' in data['pin_placement']:
            for pin in data['pin_placement']['pins']:
                name = pin.get('name')
                direction = pin.get('direction')
                if name and direction:
                    pins_map[name] = direction
        return pins_map
    except Exception as e:
        print(f"Warning: Could not load pins: {e}")
        return {}


def find_dead_cells(logical_db: LogicalDb, placement: Dict[str, Any], valid_outputs: Set[str] = None) -> List[str]:
    """
    Find cells that drive nothing (dead logic).
    
    Args:
        logical_db: The logical database
        placement: The current placement
        valid_outputs: Optional set of valid top-level output port names. 
                      If provided, top-level loads are only valid if they are in this set.
    """
    dead_cells = []
    
    # Exclude these types from being considered "dead" even if they have no output loads
    # DFFs are state elements, usually considered valid sinks
    keep_types = {
        'sky130_fd_sc_hd__dfbbp_1',
    }
    
    for cell_name, cell in logical_db.cells.items():
        if cell_name not in placement:
            continue
            
        if cell.cell_type in keep_types:
            continue
            
        # Check if cell drives anything
        drives_something = False
        has_outputs = False
        
        # Iterate over cell connections to find driven nets
        for port_name, net_ids in cell.connections.items():
            for net_id in net_ids:
                net = logical_db.nets.get(net_id)
                # Check if this cell drives this net
                if net and net.driver and net.driver[0] == cell_name:
                    has_outputs = True
                    
                    # Check loads
                    for load in net.loads:
                        load_cell = load[0]
                        load_port = load[1]
                        
                        # If it drives top_level, it's used
                        if load_cell == 'top_level':
                            # If we have valid_outputs restriction, check it
                            if valid_outputs is not None:
                                if load_port in valid_outputs:
                                    drives_something = True
                                    break
                            else:
                                drives_something = True
                                break
                        
                        # If it drives a placed cell, it's used
                        if load_cell in placement:
                            drives_something = True
                            break
                
                if drives_something:
                    break
            if drives_something:
                break
        
        # If no output ports/nets found, assume it's valid/used (e.g. terminator or special cell)
        if not has_outputs:
            drives_something = True
        
        if not drives_something:
            dead_cells.append(cell_name)
            
    return dead_cells


def generate_verilog_netlist(design_data: Dict[str, Any],
                            placement: Dict[str, Dict[str, Any]],
                            cts_tree: Dict[str, Any],
                            used_conb_slots: Set[str],
                            unused_inputs: List[Dict[str, Any]],
                            logical_db: LogicalDb,
                            output_file: Path,
                            clock_net_id: int):
    """
    Generate final Verilog netlist with CTS and tie-offs.
    """
    top_module = design_data['modules']['sasic_top']
    
    # Build mapping from logical cell name to physical slot name
    cell_to_slot = {}
    for cell_name, place_info in placement.items():
        slot_name = place_info.get('slot_name', cell_name)
        cell_to_slot[cell_name] = slot_name
    
    # Add CTS buffers to mapping
    for buf_slot, buf_info in cts_tree.get('buffer_assignments', {}).items():
        # Generate a logical name for the buffer
        buf_logical_name = f"cts_buf_{buf_slot}"
        cell_to_slot[buf_logical_name] = buf_slot
    
    # Add conbs to mapping
    for slot in used_conb_slots:
        conb_logical_name = f"tie_low_{slot}"
        cell_to_slot[conb_logical_name] = slot
    
    # Build lookup for tie-offs
    # (cell_name, port_name) -> (conb_slot, tie_value)
    tie_off_map = {}
    for u in unused_inputs:
        if 'conb_slot' in u:
            tie_off_map[(u['cell_name'], u['port_name'])] = (u['conb_slot'], u.get('tie_value', 'LO'))
    
    # Start writing Verilog
    with open(output_file, 'w') as f:
        f.write("// Generated by eco_generator.py\n")
        f.write("// Final netlist with CTS and power-down tie-offs\n\n")
        f.write(f"module {top_module.get('attributes', {}).get('top', 'sasic_top')} (\n")
        
        # Write ports
        ports = top_module.get('ports', {})
        port_list = []
        for port_name, port_info in ports.items():
            direction = port_info.get('direction', 'input')
            bits = port_info.get('bits', [])
            if len(bits) == 1:
                port_list.append(f"    {direction} {port_name}")
            else:
                port_list.append(f"    {direction} [{len(bits)-1}:0] {port_name}")
        
        f.write(",\n".join(port_list))
        f.write("\n);\n\n")
        
        # Write wire declarations for nets
        f.write("    // Net declarations\n")
        net_ids = set()
        for cell_name, cell in logical_db.cells.items():
            for port_name, port_nets in cell.connections.items():
                net_ids.update(port_nets)
        
        # Add clock net
        if cts_tree.get('tree'):
            # Find clock net from first DFF
            dff_sinks = []
            for cell_name, cell in logical_db.cells.items():
                if cell.cell_type == 'sky130_fd_sc_hd__dfbbp_1':
                    clk_nets = cell.connections.get('CLK', [])
                    if clk_nets:
                        net_ids.add(clk_nets[0])
                        break
        
        for net_id in sorted(net_ids):
            f.write(f"    wire net_{net_id};\n")
        f.write("\n")
        
        # Write tie-off wires
        if used_conb_slots:
            f.write("    // Tie-off wires\n")
            for slot in sorted(list(used_conb_slots)):
                f.write(f"    wire tie_low_{slot};\n")
                f.write(f"    wire tie_high_{slot};\n")
            f.write("\n")
        
        # Write conb instantiations
        if used_conb_slots:
            f.write(f"    // Tie-off cells\n")
            for slot in sorted(list(used_conb_slots)):
                # Look up cell type from placement if available, else default
                conb_logical = f"tie_low_{slot}"
                cell_type = 'sky130_fd_sc_hd__conb_1'
                if conb_logical in placement:
                    cell_type = placement[conb_logical].get('cell_type', cell_type)
                    
                f.write(f"    {cell_type} {slot} (\n")
                f.write(f"        .LO(tie_low_{slot}),\n")
                f.write(f"        .HI(tie_high_{slot})\n")
                f.write(f"    );\n")
            f.write("\n")
        
        # Write CTS buffer instantiations with proper wiring
        # Initialize dff_to_clock_wire outside the if block so it's accessible later
        dff_to_clock_wire = {}
        buffer_wires = {}
        
        if cts_tree.get('buffer_assignments'):
            f.write("    // Clock Tree Synthesis buffers\n")
            f.write("    // Clock tree wire declarations\n")
            
            # Generate unique wire names for each buffer output
            for buf_slot in cts_tree['buffer_assignments'].keys():
                buffer_wires[buf_slot] = f"cts_clk_{buf_slot}"
                f.write(f"    wire cts_clk_{buf_slot};\n")
            f.write("\n")
            
            # Root clock wire (connects to top-level clock port)
            root_clock_net = clock_net_id
            f.write(f"    // Root clock connects to top-level clk port\n")
            f.write(f"    assign net_{root_clock_net} = clk;\n\n")
            
            # Function to traverse tree and generate buffer connections
            def write_buffer_connections(tree_node, parent_wire_name, level=0):
                """Recursively write buffer connections"""
                if tree_node is None:
                    return
                
                if tree_node.get('type') == 'buffer':
                    buf_slot = tree_node['buffer_slot']
                    buf_info = cts_tree['buffer_assignments'][buf_slot]
                    cell_type = buf_info['cell_type']
                    output_wire = buffer_wires[buf_slot]
                    
                    # Write buffer instantiation
                    f.write(f"    {cell_type} {buf_slot} (\n")
                    f.write(f"        .A({parent_wire_name}),\n")
                    f.write(f"        .Y({output_wire})\n")
                    f.write(f"    );\n")
                    
                    # Recursively connect to children
                    if tree_node.get('left'):
                        write_buffer_connections(tree_node['left'], output_wire, level + 1)
                    if tree_node.get('right'):
                        write_buffer_connections(tree_node['right'], output_wire, level + 1)
                elif tree_node.get('type') == 'sink':
                    # Map DFF to its clock wire (parent buffer output)
                    sink = tree_node.get('sink', {})
                    dff_name = sink.get('cell_name', '')
                    if dff_name:
                        dff_to_clock_wire[dff_name] = parent_wire_name
                elif tree_node.get('type') == 'group':
                    # Group of sinks - connect all to parent wire
                    for sink in tree_node.get('sinks', []):
                        dff_name = sink.get('cell_name', '')
                        if dff_name:
                            dff_to_clock_wire[dff_name] = parent_wire_name
            
            # Start from root of tree
            root_tree = cts_tree.get('tree')
            if root_tree:
                # Find root buffer (top level of tree)
                if root_tree.get('type') == 'buffer':
                    root_wire = f"net_{root_clock_net}"
                    write_buffer_connections(root_tree, root_wire)
                elif root_tree.get('type') == 'sink':
                    # Single DFF - connect directly to clock
                    sink = root_tree.get('sink', {})
                    dff_name = sink.get('cell_name', '')
                    if dff_name:
                        dff_to_clock_wire[dff_name] = f"net_{root_clock_net}"
                elif root_tree.get('type') == 'group':
                    # Group of sinks - connect all to root clock
                    for sink in root_tree.get('sinks', []):
                        dff_name = sink.get('cell_name', '')
                        if dff_name:
                            dff_to_clock_wire[dff_name] = f"net_{root_clock_net}"
            
            f.write("\n")
        
        # Write cell instantiations
        f.write("    // Logic cells\n")
        for cell_name, cell in logical_db.cells.items():
            if cell_name not in placement:
                continue
            
            slot_name = cell_to_slot.get(cell_name, cell_name)
            cell_type = cell.cell_type
            connections = cell.connections
            
            f.write(f"    {cell_type} {slot_name} (\n")
            
            # Write port connections
            port_conns = []
            for port_name, net_ids in connections.items():
                if not net_ids:
                    continue
                
                net_id = net_ids[0]  # Use first net
                
                # Check if this is a DFF CLK port that should connect to CTS
                is_clk_port = (cell.cell_type == 'sky130_fd_sc_hd__dfbbp_1' and 
                             port_name == 'CLK')
                
                # Check if this input should be tied off
                tie_info = tie_off_map.get((cell_name, port_name))
                
                if tie_info:
                    conb_slot, tie_val = tie_info
                    if tie_val == 'HI':
                        port_conns.append(f"        .{port_name}(tie_high_{conb_slot})")
                    else:
                        port_conns.append(f"        .{port_name}(tie_low_{conb_slot})")
                elif is_clk_port and cts_tree.get('tree'):
                    # Connect DFF CLK to clock tree wire
                    # Check if we have a mapping, otherwise use root clock
                    if 'dff_to_clock_wire' in locals() and cell_name in dff_to_clock_wire:
                        clock_wire = dff_to_clock_wire[cell_name]
                        port_conns.append(f"        .{port_name}({clock_wire})")
                    else:
                        # Fallback: connect to root clock
                        port_conns.append(f"        .{port_name}(net_{clock_net_id})")
                else:
                    port_conns.append(f"        .{port_name}(net_{net_id})")
            
            f.write(",\n".join(port_conns))
            f.write("\n    );\n\n")
        
        f.write("endmodule\n")
    
    print(f"Generated Verilog netlist: {output_file}")


def save_placement_map(placement: Dict[str, Dict[str, Any]],
                     cts_buffers: List[str],
                     conb_slots: Set[str],
                     output_file: Path,
                     design_name: str,
                     cts_tree: Dict[str, Any] = None):
    """Save updated placement map with CTS buffers and conb"""
    output_data = {
        'design_name': design_name,
        'total_cells': len(placement) + len(cts_buffers) + len(conb_slots),
        'placement': placement.copy(),
        'cts_buffers': cts_buffers,
        'conb_slots': list(conb_slots),
        'metadata': {
            'has_cts': len(cts_buffers) > 0,
            'has_tie_off': len(conb_slots) > 0
        }
    }
    
    # Save the tree structure for visualization (if provided)
    if cts_tree:
        # Convert tree to JSON-serializable format (remove function references)
        tree_copy = {}
        if cts_tree.get('tree'):
            tree_copy['tree'] = serialize_tree_node(cts_tree['tree'])
        if cts_tree.get('buffer_assignments'):
            # Only save essential buffer info (x, y, level, cell_type)
            tree_copy['buffer_assignments'] = {
                k: {
                    'x': v['x'],
                    'y': v['y'],
                    'cell_type': v['cell_type'],
                    'level': v.get('level', 0)
                }
                for k, v in cts_tree['buffer_assignments'].items()
            }
        output_data['cts_tree'] = tree_copy
    
    # Write the file (this was previously unreachable code!)
    with open(output_file, 'w') as f:
        json.dump(output_data, f, indent=2)
    
    print(f"Saved placement map: {output_file}")


def serialize_tree_node(node):
    """Convert tree node to JSON-serializable format"""
    if node is None:
        return None
    
    result = {'type': node.get('type')}
    
    if node.get('type') == 'buffer':
        result['buffer_slot'] = node.get('buffer_slot')
        result['x'] = node.get('x')
        result['y'] = node.get('y')
        if node.get('left'):
            result['left'] = serialize_tree_node(node['left'])
        if node.get('right'):
            result['right'] = serialize_tree_node(node['right'])
    elif node.get('type') == 'sink':
        result['sink'] = node.get('sink', {})
    elif node.get('type') == 'group':
        result['sinks'] = node.get('sinks', [])
    
    return result


def main():
    if len(sys.argv) < 2:
        print("Usage: python eco_generator.py <design_name>")
        print("Example: python eco_generator.py 6502")
        sys.exit(1)
    
    design_name = sys.argv[1]
    
    print("="*80)
    print(f"ECO GENERATOR: CTS & Power-Down Tie-Off")
    print(f"Design: {design_name}")
    print("="*80)
    
    # Setup file paths
    fabric_dir = Path('fabric')
    fabric_path = fabric_dir / 'fabric.yaml'
    fabric_cells_path = fabric_dir / 'fabric_cells.yaml'
    designs_dir = Path('designs')
    design_file = designs_dir / f'{design_name}_mapped.json'
    build_dir = Path('build') / design_name
    placement_file = build_dir / f'{design_name}_placement.json'
    
    # Check for SA placement first, then fall back to greedy placement
    sa_placement_file = build_dir / f'{design_name}_simulated_annealing_placement.json'
    if sa_placement_file.exists():
        placement_file = sa_placement_file
        print(f"Using SA placement: {placement_file}")
    else:
        print(f"Using greedy placement: {placement_file}")
    
    # Check files
    missing_files = []
    for path, desc in [
        (fabric_path, "Fabric metadata"),
        (fabric_cells_path, "Fabric cells"),
        (design_file, f"{design_name} netlist"),
        (placement_file, "Placement file")
    ]:
        if not path.exists():
            missing_files.append((path, desc))
    
    if missing_files:
        print("Error: Missing required files:")
        for path, desc in missing_files:
            print(f"  - {desc}: {path}")
        sys.exit(1)
    
    # Load data
    print("\nLoading data...")
    fabric_metadata = load_yaml(fabric_path)
    fabric_cells_data = load_yaml(fabric_cells_path)
    with open(design_file, 'r') as f:
        design_data = json.load(f)
    
    logical_db, _ = parse_design(design_file)
    placement = load_placement(placement_file)
    
    # Fill in cell types from logical_db
    for cell_name, place_info in placement.items():
        if 'cell_type' not in place_info or place_info['cell_type'] is None:
            cell = logical_db.cells.get(cell_name)
            if cell:
                place_info['cell_type'] = cell.cell_type
    
    print(f"  Loaded {len(placement)} placed cells")
    
    # Find clock port
    top_module = design_data['modules']['sasic_top']
    ports = top_module.get('ports', {})
    clock_port = None
    clock_net_id = None
    
    for port_name, port_info in ports.items():
        if port_name.lower() in ['clk', 'clock']:
            clock_port = port_name
            clock_net_id = port_info.get('bits', [None])[0]
            break
    
    if not clock_port:
        print("Warning: No clock port found. Assuming net 2 is clock.")
        clock_net_id = 2
    
    print(f"  Clock port: {clock_port}, net: {clock_net_id}")
    
    # Create ECO reporter
    eco_reporter = EcoReporter(design_name)

    # Step 1: Find DFF sinks
    print("\n=== Step 1: Finding DFF sinks ===")
    dff_sinks = find_dff_sinks(logical_db, placement)
    print(f"Found {len(dff_sinks)} DFF sinks")
    
    if not dff_sinks:
        print("Warning: No DFFs found. Skipping CTS.")
        cts_tree = {'tree': None, 'buffer_assignments': {}, 'used_buffers': []}
    else:
        # Step 2: Find unused buffers
        print("\n=== Step 2: Finding unused buffers ===")
        available_buffers = find_unused_buffers(fabric_cells_data, fabric_metadata, placement)
        total_available_buffers = len(available_buffers)  # Save count before buffers are consumed
        print(f"Found {total_available_buffers} unused buffers/inverters")
        
        # Step 3: Build H-Tree CTS
        print("\n=== Step 3: Building H-Tree clock tree ===")
        cts_tree = build_htree_cts(dff_sinks, available_buffers, clock_net_id)
        print(f"  Used {len(cts_tree['used_buffers'])} buffers for CTS")
        
        # Calculate and print detailed tree metrics
        buffer_assignments = cts_tree.get('buffer_assignments', {})
        tree = cts_tree.get('tree')
        
        if tree and buffer_assignments:
            # Calculate tree depth
            def max_depth(node, current_depth=0):
                if node is None:
                    return current_depth
                if node.get('type') == 'buffer':
                    left_depth = max_depth(node.get('left'), current_depth + 1)
                    right_depth = max_depth(node.get('right'), current_depth + 1)
                    return max(left_depth, right_depth)
                return current_depth
            
            depth = max_depth(tree)
            print(f"  Tree depth: {depth} levels")
            
            # Calculate branching factor
            def count_fanout(node):
                if node is None:
                    return []
                if node.get('type') == 'buffer':
                    fanouts = [2]  # Left + right
                    fanouts.extend(count_fanout(node.get('left')))
                    fanouts.extend(count_fanout(node.get('right')))
                    return fanouts
                return []
            
            fanouts = count_fanout(tree)
            if fanouts:
                avg_fanout = sum(fanouts) / len(fanouts)
                max_fanout = max(fanouts)
                min_fanout = min(fanouts)
                print(f"  Branching factor - Avg: {avg_fanout:.2f}, Max: {max_fanout}, Min: {min_fanout}")
            
            # Count leaf buffers (buffers that directly drive DFFs)
            def count_leaf_buffers(node):
                if node is None:
                    return 0
                if node.get('type') == 'buffer':
                    left = node.get('left')
                    right = node.get('right')
                    # Leaf if both children are sinks or groups
                    is_leaf = ((left and left.get('type') in ['sink', 'group']) and
                              (right and right.get('type') in ['sink', 'group']))
                    count = 1 if is_leaf else 0
                    count += count_leaf_buffers(left)
                    count += count_leaf_buffers(right)
                    return count
                return 0
            
            leaf_count = count_leaf_buffers(tree)
            print(f"  Leaf buffers (directly drive DFFs): {leaf_count}")
            
            # Find root buffer
            if tree.get('type') == 'buffer':
                root_buf = tree.get('buffer_slot', 'N/A')
                root_info = buffer_assignments.get(root_buf, {})
                root_x = root_info.get('x', 0)
                root_y = root_info.get('y', 0)
                print(f"  Root buffer: {root_buf} at ({root_x:.1f}, {root_y:.1f})")
        else:
            print(f"  Tree levels: {max([b.get('level', 0) for b in buffer_assignments.values()] + [0]) + 1}")
        
        # Update placement with CTS buffers
        for buf_slot in cts_tree['used_buffers']:
            buf_info = cts_tree['buffer_assignments'][buf_slot]
            placement[f"cts_buf_{buf_slot}"] = {
                'slot_name': buf_slot,
                'x': buf_info['x'],
                'y': buf_info['y'],
                'cell_type': buf_info['cell_type']
            }
    
    # Step 4: Find unused conbs for tie-low
    print("\n=== Step 4: Finding tie-low cells ===")
    available_conbs = find_unused_conbs(fabric_cells_data, fabric_metadata, placement)
    print(f"  Found {len(available_conbs)} unused conb_1 cells available")
    
    # Step 5: Find unused inputs and dead logic
    print("\n=== Step 5: Finding and assigning unused inputs ===")
    
    # 5a. Find floating inputs
    unused_inputs = find_unused_inputs(logical_db, placement)
    print(f"  Found {len(unused_inputs)} floating inputs")
    
    # Load pins to validate top-level outputs
    pins_file = Path('fabric/pins.yaml')
    pins_map = load_pins(pins_file)
    valid_outputs = {name for name, direction in pins_map.items() if direction == 'OUTPUT'}
    if valid_outputs:
        print(f"  Loaded {len(valid_outputs)} valid output pins from {pins_file}")
    
    # 5b. Find dead logic iteratively
    print("  Iteratively finding dead logic...")
    all_dead_cells = set()
    iteration = 0
    
    # Create a working copy of placement to remove dead cells from
    # This ensures that cells driving only dead cells are also found as dead in subsequent iterations
    working_placement = placement.copy()
    
    while True:
        iteration += 1
        current_dead = find_dead_cells(logical_db, working_placement, valid_outputs if valid_outputs else None)
        
        new_dead = []
        for cell in current_dead:
            if cell not in all_dead_cells:
                new_dead.append(cell)
                all_dead_cells.add(cell)
                
                # Log to ECO reporter before removal
                drivers = get_cell_drivers(cell, logical_db)
                eco_reporter.log_dead_removal(cell, logical_db.cells[cell], drivers)
                
                if cell in working_placement:
                    del working_placement[cell]
        
        print(f"    Iteration {iteration}: Found {len(new_dead)} new dead cells")
        if not new_dead:
            break
            
    dead_cells = list(all_dead_cells)
    print(f"  Found {len(dead_cells)} dead logic cells total")
    
    # Remove dead cells from placement
    for cell_name in dead_cells:
        if cell_name in placement:
            del placement[cell_name]
            
    # Filter out unused inputs that belong to dead cells
    # (Since we removed the cells, we don't need to tie off their inputs)
    if unused_inputs:
        before_count = len(unused_inputs)
        unused_inputs = [u for u in unused_inputs if u['cell_name'] not in all_dead_cells]
        after_count = len(unused_inputs)
        if before_count != after_count:
            print(f"  Removed {before_count - after_count} unused inputs belonging to dead cells")

    print(f"  Total inputs to tie off: {len(unused_inputs)}")
    
    if unused_inputs and available_conbs:
        unused_inputs, used_conb_slots = assign_tie_offs(unused_inputs, available_conbs, placement)
        print(f"  Assigned inputs to {len(used_conb_slots)} unique conb cells")
        
        # Log tie-offs to ECO reporter
        for input_info in unused_inputs:
            if 'conb_slot' in input_info:
                eco_reporter.log_tie_off(
                    input_info['cell_name'],
                    input_info['port_name'],
                    input_info['conb_slot'],
                    input_info.get('tie_value', 'LO'),
                    input_info.get('net_id')
                )
    else:
        used_conb_slots = set()
        if not available_conbs:
            print("  Warning: No unused conb_1 cells found")
        if not unused_inputs:
            print("  No unused inputs found")

    # Instantiate ALL available conb cells, regardless of whether they are used for tie-offs
    # This ensures the fabric is fully populated/configured
    print(f"  Instantiating all {len(available_conbs)} available conb_1 cells")
    
    # Create a lookup for available conbs
    conb_lookup = {c['slot_name']: c for c in available_conbs}
    all_conb_slots = set(conb_lookup.keys())
    
    for slot in all_conb_slots:
        if slot in conb_lookup:
            conb_info = conb_lookup[slot]
            # Use 'tie_low_{slot}' as the key to avoid collision with potential future keys
            placement[f"tie_low_{slot}"] = {
                'slot_name': slot,
                'x': conb_info['x'],
                'y': conb_info['y'],
                'cell_type': conb_info.get('cell_type', 'sky130_fd_sc_hd__conb_1')
            }

    # Step 6: Generate outputs
    print("\n=== Step 6: Generating outputs ===")
    build_dir.mkdir(parents=True, exist_ok=True)
    
    # Generate ECO report
    eco_report_file = build_dir / "eco_report.txt"
    eco_reporter.generate_report(eco_report_file)
    print(f"Generated ECO report: {eco_report_file}")
    
    # Save updated placement map
    placement_map_file = build_dir / f'{design_name}.map'
    save_placement_map(
        placement,
        cts_tree.get('used_buffers', []),
        all_conb_slots,
        placement_map_file,
        design_name,
        cts_tree
    )
    
    # Generate final Verilog
    final_verilog_file = build_dir / f'{design_name}_final.v'
    
    # Debug: Check cts_tree structure
    if cts_tree.get('buffer_assignments'):
        print(f"  CTS tree has {len(cts_tree['buffer_assignments'])} buffer assignments")
    else:
        print(f"  Warning: CTS tree has no buffer_assignments")
        print(f"  Tree keys: {list(cts_tree.keys())}")
    
    generate_verilog_netlist(
        design_data,
        placement,
        cts_tree,
        all_conb_slots,
        unused_inputs,
        logical_db,
        final_verilog_file,
        clock_net_id
    )
    
    print("\n" + "="*80)
    print("ECO GENERATION COMPLETE")
    print("="*80)
    
    # Print comprehensive summary
    print(f"\n=== Clock Tree Synthesis Results ===")
    print(f"Design: {design_name}\n")
    
    dff_count = len(dff_sinks) if dff_sinks else 0
    cts_buffers_used = len(cts_tree.get('used_buffers', []))
    
    print(f"DFF Coverage:")
    print(f"  Total DFFs: {dff_count}")
    if cts_tree.get('tree'):
        # Count DFFs in tree
        def count_dffs_in_tree(node):
            if node is None:
                return 0
            if node.get('type') == 'sink':
                return 1
            elif node.get('type') == 'group':
                return len(node.get('sinks', []))
            elif node.get('type') == 'buffer':
                return count_dffs_in_tree(node.get('left')) + count_dffs_in_tree(node.get('right'))
            return 0
        dffs_in_tree = count_dffs_in_tree(cts_tree.get('tree'))
        print(f"  DFFs Assigned: {dffs_in_tree} {'✓' if dffs_in_tree == dff_count else '✗'}")
        print(f"  Coverage: {100.0 * dffs_in_tree / max(dff_count, 1):.1f}%")
    else:
        print(f"  DFFs Assigned: 0 ✗")
        print(f"  Coverage: 0.0%")
    
    print(f"\nBuffer Utilization:")
    available_count = total_available_buffers if 'total_available_buffers' in locals() else 0
    print(f"  Total Available Buffers: {available_count}")
    print(f"  Buffers Used in CTS: {cts_buffers_used}")
    if available_count > 0:
        print(f"  Utilization: {100.0 * cts_buffers_used / available_count:.2f}%")
        print(f"  Remaining: {available_count - cts_buffers_used}")
    
    if cts_tree.get('tree') and cts_tree.get('buffer_assignments'):
        buffer_assignments = cts_tree['buffer_assignments']
        tree = cts_tree['tree']
        
        # Calculate tree depth
        def max_depth(node, current_depth=0):
            if node is None:
                return current_depth
            if node.get('type') == 'buffer':
                left_depth = max_depth(node.get('left'), current_depth + 1)
                right_depth = max_depth(node.get('right'), current_depth + 1)
                return max(left_depth, right_depth)
            return current_depth
        
        depth = max_depth(tree)
        
        print(f"\nTree Structure:")
        print(f"  Tree Depth: {depth}")
        if tree.get('type') == 'buffer':
            root_buf = tree.get('buffer_slot', 'N/A')
            root_info = buffer_assignments.get(root_buf, {})
            root_x = root_info.get('x', 0)
            root_y = root_info.get('y', 0)
            print(f"  Root Buffer: {root_buf} at ({root_x:.1f}, {root_y:.1f})")
        print(f"  Total Internal Nodes: {len(buffer_assignments)}")
        
        # Count leaf buffers
        def count_leaf_buffers(node):
            if node is None:
                return 0
            if node.get('type') == 'buffer':
                left = node.get('left')
                right = node.get('right')
                is_leaf = ((left and left.get('type') in ['sink', 'group']) and
                          (right and right.get('type') in ['sink', 'group']))
                count = 1 if is_leaf else 0
                count += count_leaf_buffers(left)
                count += count_leaf_buffers(right)
                return count
            return 0
        
        leaf_count = count_leaf_buffers(tree)
        print(f"  Total Leaf Buffers: {leaf_count}")
        
        # Fanout analysis
        def count_fanout(node):
            if node is None:
                return []
            if node.get('type') == 'buffer':
                fanouts = [2]  # Left + right
                fanouts.extend(count_fanout(node.get('left')))
                fanouts.extend(count_fanout(node.get('right')))
                return fanouts
            return []
        
        fanouts = count_fanout(tree)
        if fanouts:
            max_fanout = max(fanouts)
            min_fanout = min(fanouts)
            avg_fanout = sum(fanouts) / len(fanouts)
            print(f"\nFanout Analysis:")
            print(f"  Max Fanout: {max_fanout}")
            print(f"  Min Fanout: {min_fanout}")
            print(f"  Average Fanout: {avg_fanout:.2f}")
    
    print(f"\n=== CTS Complete ===")
    print(f"\nOutput files:")
    print(f"  - {placement_map_file}")
    print(f"  - {final_verilog_file}")
    print(f"  - CTS buffers: {cts_buffers_used}")
    print(f"  - Tie-off inputs: {len(unused_inputs)}")
    print("="*80)


if __name__ == '__main__':
    main()

