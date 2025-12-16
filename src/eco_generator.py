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
    """Load placement from JSON file"""
    if not placement_file.exists():
        print(f"Error: Placement file not found: {placement_file}", file=sys.stderr)
        sys.exit(1)
    
    with open(placement_file, 'r') as f:
        data = json.load(f)
    
    # Handle different placement file formats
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


def find_unused_conb(fabric_cells_data: Dict[str, Any],
                     fabric_metadata: Dict[str, Any],
                     placement: Dict[str, Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """
    Find one unused conb_1 cell for tie-low.
    
    Returns: {slot_name, x, y} or None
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
    
    # Find first unused conb_1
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
            
            if cell_type == 'sky130_fd_sc_hd__conb_1':
                return {
                    'slot_name': cell_name,
                    'x': cell.get('x', 0.0),
                    'y': cell.get('y', 0.0)
                }
    
    return None


def find_all_unused_fabric_cells(fabric_cells_data: Dict[str, Any],
                                  fabric_metadata: Dict[str, Any],
                                  placement: Dict[str, Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """
    Find ALL unused fabric cells, grouped by cell type.
    
    Returns: {cell_type: [{slot_name, x, y, cell_type}, ...]}
    
    This finds all cells in the fabric that are NOT used by the design,
    including logic cells (NAND, OR, AND, INV), buffers, DFFs, and tie cells.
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
    
    # Cell types that need tie-off (have inputs that can float)
    # Exclude TAP, DECAP, FILL - they don't have logic inputs
    logic_cell_types = {
        'sky130_fd_sc_hd__nand2_2',
        'sky130_fd_sc_hd__or2_2',
        'sky130_fd_sc_hd__and2_2',
        'sky130_fd_sc_hd__clkinv_2',
        'sky130_fd_sc_hd__clkbuf_4',
        'sky130_fd_sc_hd__dfbbp_1',
        'sky130_fd_sc_hd__conb_1',  # Include conb for tracking
    }
    
    unused_cells = {}  # {cell_type: [cells]}
    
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
            
            # Only include logic cells that need tie-off
            if cell_type in logic_cell_types:
                if cell_type not in unused_cells:
                    unused_cells[cell_type] = []
                unused_cells[cell_type].append({
                    'slot_name': cell_name,
                    'x': cell.get('x', 0.0),
                    'y': cell.get('y', 0.0),
                    'cell_type': cell_type
                })
    
    return unused_cells


def find_all_unused_conb_cells(fabric_cells_data: Dict[str, Any],
                                fabric_metadata: Dict[str, Any],
                                placement: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Find ALL unused conb_1 cells for distributing tie-off fanout.
    
    Returns: List of {slot_name, x, y, cell_type}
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
    
    unused_conb = []
    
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
            
            if cell_type == 'sky130_fd_sc_hd__conb_1':
                unused_conb.append({
                    'slot_name': cell_name,
                    'x': cell.get('x', 0.0),
                    'y': cell.get('y', 0.0),
                    'cell_type': cell_type
                })
    
    return unused_conb


def assign_cells_to_tie_cells(unused_logic_cells: List[Dict[str, Any]],
                               available_tie_cells: List[Dict[str, Any]],
                               max_fanout: int = 100) -> Dict[str, List[Dict[str, Any]]]:
    """
    Assign unused logic cells to tie cells, balancing fanout.
    
    Uses a nearest-neighbor approach with fanout limiting to ensure:
    1. Each cell connects to its nearest available tie cell
    2. No tie cell has more than max_fanout connections
    
    Args:
        unused_logic_cells: List of unused cells needing tie-off
        available_tie_cells: List of available conb_1 cells
        max_fanout: Maximum number of inputs per tie cell
        
    Returns: {tie_cell_slot_name: [assigned cells]}
    """
    if not available_tie_cells:
        return {}
    
    if not unused_logic_cells:
        return {}
    
    # Initialize assignment dict and fanout counters
    assignments = {tc['slot_name']: [] for tc in available_tie_cells}
    tie_cell_map = {tc['slot_name']: tc for tc in available_tie_cells}
    fanout_count = {tc['slot_name']: 0 for tc in available_tie_cells}
    
    # Sort cells by position to improve locality
    unused_logic_cells_sorted = sorted(unused_logic_cells, key=lambda c: (c['x'], c['y']))
    
    for cell in unused_logic_cells_sorted:
        cell_x, cell_y = cell['x'], cell['y']
        
        # Find nearest tie cell that isn't at max fanout
        best_tie = None
        best_dist = float('inf')
        
        for tc_slot, tc in tie_cell_map.items():
            if fanout_count[tc_slot] >= max_fanout:
                continue
            
            dx = tc['x'] - cell_x
            dy = tc['y'] - cell_y
            dist = math.sqrt(dx*dx + dy*dy)
            
            if dist < best_dist:
                best_dist = dist
                best_tie = tc_slot
        
        if best_tie is None:
            # All tie cells at max fanout, find any with space or use first
            # Increase limit for this cell
            for tc_slot in tie_cell_map:
                best_tie = tc_slot
                break
        
        if best_tie:
            assignments[best_tie].append(cell)
            fanout_count[best_tie] += 1
    
    # Filter out tie cells with no assignments
    assignments = {k: v for k, v in assignments.items() if v}
    
    return assignments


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
                       placement: Dict[str, Dict[str, Any]],
                       conb_slot: Dict[str, Any]) -> List[Dict[str, Any]]:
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
                    'net_id': net_ids[0] if net_ids else None
                })
    
    return unused_inputs


def generate_verilog_netlist(design_data: Dict[str, Any],
                            placement: Dict[str, Dict[str, Any]],
                            cts_tree: Dict[str, Any],
                            conb_slot: Optional[Dict[str, Any]],
                            unused_inputs: List[Dict[str, Any]],
                            logical_db: LogicalDb,
                            output_file: Path,
                            clock_net_id: int,
                            design_name: str = None,
                            tie_cell_assignments: Dict[str, List[Dict[str, Any]]] = None,
                            all_unused_cells: Dict[str, List[Dict[str, Any]]] = None):
    """
    Generate final Verilog netlist with CTS, tie-offs, and ALL unused fabric cells.
    
    Args:
        tie_cell_assignments: {tie_cell_slot_name: [cells to tie to this cell]}
        all_unused_cells: {cell_type: [unused cells]} - for including in placement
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
    
    # Add conb to mapping
    if conb_slot:
        conb_logical_name = "tie_low_conb"
        cell_to_slot[conb_logical_name] = conb_slot['slot_name']
    
    # Start writing Verilog
    with open(output_file, 'w') as f:
        f.write("// Generated by eco_generator.py\n")
        f.write("// Final netlist with CTS and power-down tie-offs\n\n")
        # Use design_name as module name to match DEF DESIGN name
        # If design name starts with a number, prefix with "top_" (Verilog requires identifiers to start with letter/underscore)
        module_name = design_name if design_name else top_module.get('attributes', {}).get('top', 'sasic_top')
        if module_name and module_name[0].isdigit():
            module_name = f"top_{module_name}"
        f.write(f"module {module_name} (\n")
        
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
        
        # Write tie-low wire
        if conb_slot:
            f.write("    wire tie_low;\n\n")
        
        # Write conb instantiation
        if conb_slot:
            f.write(f"    // Tie-low cell\n")
            f.write(f"    sky130_fd_sc_hd__conb_1 {conb_slot['slot_name']} (\n")
            f.write(f"        .LO(tie_low)\n")
            f.write(f"    );\n\n")
        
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
                    
                    # Determine output pin name based on cell type
                    # Buffers (buf_*, clkbuf_*) use .X(), Inverters (inv_*, clkinv_*) use .Y()
                    if 'inv' in cell_type:
                        output_pin = 'Y'
                    else:
                        output_pin = 'X'
                    
                    # Write buffer instantiation
                    f.write(f"    {cell_type} {buf_slot} (\n")
                    f.write(f"        .A({parent_wire_name}),\n")
                    f.write(f"        .{output_pin}({output_wire})\n")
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
            # CRITICAL: Use the SLOT's cell_type, not the logical cell's type!
            # The placement contains the actual physical slot type
            cell_type = placement[cell_name]['cell_type']
            connections = cell.connections
            
            f.write(f"    {cell_type} {slot_name} (\n")
            
            # Write port connections
            port_conns = []
            for port_name, net_ids in connections.items():
                if not net_ids:
                    continue
                
                net_id = net_ids[0]  # Use first net
                
                # Fix output pin name for sky130 cells:
                # Buffers use .X(), everything else uses .Y()
                actual_port_name = port_name
                if port_name == 'Y':
                    # Check if this is a buffer cell (output should be X, not Y)
                    if 'buf' in cell_type and 'inv' not in cell_type:
                        actual_port_name = 'X'
                
                # Check if this is a DFF CLK port that should connect to CTS
                is_clk_port = (cell.cell_type == 'sky130_fd_sc_hd__dfbbp_1' and 
                             port_name == 'CLK')
                
                # Check if this input should be tied off
                is_tied_off = False
                for unused in unused_inputs:
                    if unused['cell_name'] == cell_name and unused['port_name'] == port_name:
                        is_tied_off = True
                        break
                
                if is_tied_off and conb_slot:
                    port_conns.append(f"        .{actual_port_name}(tie_low)")
                elif is_clk_port and cts_tree.get('tree'):
                    # Connect DFF CLK to clock tree wire
                    # Check if we have a mapping, otherwise use root clock
                    if 'dff_to_clock_wire' in locals() and cell_name in dff_to_clock_wire:
                        clock_wire = dff_to_clock_wire[cell_name]
                        port_conns.append(f"        .{actual_port_name}({clock_wire})")
                    else:
                        # Fallback: connect to root clock
                        port_conns.append(f"        .{actual_port_name}(net_{clock_net_id})")
                else:
                    port_conns.append(f"        .{actual_port_name}(net_{net_id})")
            
            f.write(",\n".join(port_conns))
            f.write("\n    );\n\n")
        
        # Track which slots have been instantiated (to avoid duplicates)
        instantiated_slots = set()
        for cell_name, place_info in placement.items():
            slot_name = place_info.get('slot_name', cell_name)
            instantiated_slots.add(slot_name)
        
        # Also add the old tie-low conb_slot if it was instantiated earlier
        if conb_slot:
            instantiated_slots.add(conb_slot['slot_name'])
        
        # ============================================================
        # Write ALL UNUSED fabric cells with inputs tied off
        # ============================================================
        if tie_cell_assignments:
            f.write("    // ============================================\n")
            f.write("    // UNUSED FABRIC CELLS - Power-down tie-off\n")
            f.write("    // ============================================\n\n")
            
            # First, declare wires for each tie cell output
            f.write("    // Tie cell output wires\n")
            for i, tie_slot in enumerate(tie_cell_assignments.keys()):
                f.write(f"    wire tie_low_{i};\n")
            f.write("\n")
            
            # Instantiate all tie cells (conb_1) - SKIP if already instantiated
            f.write("    // Tie cells (conb_1) - distributed for fanout balancing\n")
            tie_slot_to_wire = {}
            for i, tie_slot in enumerate(tie_cell_assignments.keys()):
                tie_wire = f"tie_low_{i}"
                tie_slot_to_wire[tie_slot] = tie_wire
                
                # Skip if already instantiated in the logic cells section
                if tie_slot in instantiated_slots:
                    f.write(f"    // {tie_slot} already instantiated above\n")
                    continue
                
                instantiated_slots.add(tie_slot)
                f.write(f"    sky130_fd_sc_hd__conb_1 {tie_slot} (\n")
                f.write(f"        .LO({tie_wire})\n")
                f.write(f"    );\n\n")
            
            # Now instantiate all unused cells with inputs tied to their assigned tie cell
            f.write("    // Unused logic cells with inputs tied low\n")
            
            # Define input pins for each cell type
            cell_type_inputs = {
                'sky130_fd_sc_hd__nand2_2': ['A', 'B'],
                'sky130_fd_sc_hd__or2_2': ['A', 'B'],
                'sky130_fd_sc_hd__and2_2': ['A', 'B'],
                'sky130_fd_sc_hd__clkinv_2': ['A'],
                'sky130_fd_sc_hd__clkbuf_4': ['A'],
                'sky130_fd_sc_hd__dfbbp_1': ['D', 'CLK', 'SET_B', 'RESET_B'],
            }
            
            # Define output pins for each cell type (to leave unconnected)
            cell_type_outputs = {
                'sky130_fd_sc_hd__nand2_2': 'Y',
                'sky130_fd_sc_hd__or2_2': 'X',
                'sky130_fd_sc_hd__and2_2': 'X',
                'sky130_fd_sc_hd__clkinv_2': 'Y',
                'sky130_fd_sc_hd__clkbuf_4': 'X',
                'sky130_fd_sc_hd__dfbbp_1': None,  # Multiple outputs, leave all unconnected
            }
            
            for tie_slot, assigned_cells in tie_cell_assignments.items():
                tie_wire = tie_slot_to_wire[tie_slot]
                for cell in assigned_cells:
                    cell_type = cell['cell_type']
                    slot_name = cell['slot_name']
                    
                    # Skip conb cells - they're tie cells, not logic cells
                    if cell_type == 'sky130_fd_sc_hd__conb_1':
                        continue
                    
                    # Skip if already instantiated in the logic/used cells section
                    if slot_name in instantiated_slots:
                        continue
                    
                    instantiated_slots.add(slot_name)
                    input_pins = cell_type_inputs.get(cell_type, ['A'])
                    
                    f.write(f"    {cell_type} {slot_name} (\n")
                    port_conns = []
                    for pin in input_pins:
                        port_conns.append(f"        .{pin}({tie_wire})")
                    f.write(",\n".join(port_conns))
                    f.write("\n    );\n\n")
        
        f.write("endmodule\n")
    
    print(f"Generated Verilog netlist: {output_file}")


def save_placement_map(placement: Dict[str, Dict[str, Any]],
                     cts_buffers: List[str],
                     conb_slot: Optional[str],
                     output_file: Path,
                     design_name: str,
                     cts_tree: Dict[str, Any] = None,
                     all_unused_cells: Dict[str, List[Dict[str, Any]]] = None,
                     tie_cell_assignments: Dict[str, List[Dict[str, Any]]] = None):
    """Save updated placement map with CTS buffers, ALL fabric cells (used and unused)"""
    
    # Build complete placement including unused cells
    complete_placement = placement.copy()
    
    # Add unused cells with status="unused" and their tie cell assignment
    unused_cell_count = 0
    if tie_cell_assignments:
        # Build reverse mapping: cell_slot -> tie_cell_slot
        cell_to_tie = {}
        for tie_slot, cells in tie_cell_assignments.items():
            for cell in cells:
                cell_to_tie[cell['slot_name']] = tie_slot
        
        # Add all unused cells to placement
        if all_unused_cells:
            for cell_type, cells in all_unused_cells.items():
                for cell in cells:
                    slot_name = cell['slot_name']
                    # Skip if already in placement (e.g., used by CTS)
                    if slot_name in complete_placement:
                        continue
                    complete_placement[slot_name] = {
                        'slot_name': slot_name,
                        'x': cell['x'],
                        'y': cell['y'],
                        'cell_type': cell_type,
                        'status': 'unused',
                        'tie_cell': cell_to_tie.get(slot_name)
                    }
                    unused_cell_count += 1
    
    output_data = {
        'design_name': design_name,
        'total_cells': len(complete_placement),
        'used_cells': len(placement) + len(cts_buffers) + (1 if conb_slot else 0),
        'unused_cells': unused_cell_count,
        'placement': complete_placement,
        'cts_buffers': cts_buffers,
        'conb_slots': list(tie_cell_assignments.keys()) if tie_cell_assignments else [],
        'metadata': {
            'has_cts': len(cts_buffers) > 0,
            'has_tie_off': tie_cell_assignments is not None and len(tie_cell_assignments) > 0,
            'tie_cells_used': len(tie_cell_assignments) if tie_cell_assignments else 0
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
    
    # Write the file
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
    
    # Check for placement files in order of preference:
    # 1. SA placement JSON
    # 2. Placement JSON
    # 3. Placement map (.map)
    placement_file = None
    sa_placement_file = build_dir / f'{design_name}_simulated_annealing_placement.json'
    placement_json_file = build_dir / f'{design_name}_placement.json'
    placement_map_file = build_dir / f'{design_name}_placement.map'
    
    if sa_placement_file.exists():
        placement_file = sa_placement_file
        print(f"Using SA placement: {placement_file}")
    elif placement_json_file.exists():
        placement_file = placement_json_file
        print(f"Using placement JSON: {placement_file}")
    elif placement_map_file.exists():
        placement_file = placement_map_file
        print(f"Using placement map: {placement_file}")
    else:
        placement_file = placement_json_file  # Will error out below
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
        print(f"Found {len(available_buffers)} unused buffers/inverters")
        
        # Step 3: Build H-Tree CTS
        print("\n=== Step 3: Building H-Tree clock tree ===")
        cts_tree = build_htree_cts(dff_sinks, available_buffers, clock_net_id)
        print(f"  Used {len(cts_tree['used_buffers'])} buffers for CTS")
        print(f"  Tree levels: {max([b.get('level', 0) for b in cts_tree['buffer_assignments'].values()] + [0]) + 1}")
        
        # Update placement with CTS buffers
        for buf_slot in cts_tree['used_buffers']:
            buf_info = cts_tree['buffer_assignments'][buf_slot]
            placement[f"cts_buf_{buf_slot}"] = {
                'slot_name': buf_slot,
                'x': buf_info['x'],
                'y': buf_info['y'],
                'cell_type': buf_info['cell_type']
            }
    
    # Step 4: Find ALL unused fabric cells
    print("\n=== Step 4: Finding ALL unused fabric cells ===")
    all_unused_cells = find_all_unused_fabric_cells(fabric_cells_data, fabric_metadata, placement)
    
    # Print summary by type
    total_unused = 0
    for cell_type, cells in all_unused_cells.items():
        print(f"  {cell_type}: {len(cells)} unused")
        total_unused += len(cells)
    print(f"  TOTAL: {total_unused} unused fabric cells")
    
    # Step 5: Find ALL unused conb cells and distribute tie-offs
    print("\n=== Step 5: Distributing tie cells for fanout balancing ===")
    available_tie_cells = find_all_unused_conb_cells(fabric_cells_data, fabric_metadata, placement)
    print(f"  Found {len(available_tie_cells)} unused conb_1 cells")
    
    # Get all unused logic cells (excluding conb cells which are the tie cells themselves)
    unused_logic_cells = []
    for cell_type, cells in all_unused_cells.items():
        if cell_type != 'sky130_fd_sc_hd__conb_1':
            unused_logic_cells.extend(cells)
    
    print(f"  Logic cells needing tie-off: {len(unused_logic_cells)}")
    
    # Assign logic cells to tie cells with fanout balancing
    # Target ~50 inputs per tie cell for good fanout
    max_fanout_per_tie = max(50, len(unused_logic_cells) // max(1, len(available_tie_cells)) + 10)
    tie_cell_assignments = assign_cells_to_tie_cells(unused_logic_cells, available_tie_cells, max_fanout=max_fanout_per_tie)
    
    print(f"  Using {len(tie_cell_assignments)} tie cells")
    
    # Print fanout statistics
    if tie_cell_assignments:
        fanouts = [len(cells) for cells in tie_cell_assignments.values()]
        print(f"  Fanout stats: min={min(fanouts)}, max={max(fanouts)}, avg={sum(fanouts)/len(fanouts):.1f}")
    
    # Keep backward compatibility with old conb_slot (use first tie cell)
    conb_slot = None
    if tie_cell_assignments:
        first_tie_slot = next(iter(tie_cell_assignments.keys()))
        # Find the tie cell info
        for tc in available_tie_cells:
            if tc['slot_name'] == first_tie_slot:
                conb_slot = tc
                break
    
    # Step 6: Find unused inputs in USED cells (for original design cells)
    print("\n=== Step 6: Finding unused inputs in design cells ===")
    unused_inputs = find_unused_inputs(logical_db, placement, conb_slot) if conb_slot else []
    print(f"  Found {len(unused_inputs)} unused inputs in design cells to tie off")
    
    # Step 7: Generate outputs
    print("\n=== Step 7: Generating outputs ===")
    build_dir.mkdir(parents=True, exist_ok=True)
    
    # Save updated placement map (includes ALL fabric cells)
    placement_map_file = build_dir / f'{design_name}.map'
    save_placement_map(
        placement,
        cts_tree.get('used_buffers', []),
        conb_slot['slot_name'] if conb_slot else None,
        placement_map_file,
        design_name,
        cts_tree,
        all_unused_cells,
        tie_cell_assignments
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
        conb_slot,
        unused_inputs,
        logical_db,
        final_verilog_file,
        clock_net_id,
        design_name,
        tie_cell_assignments,
        all_unused_cells
    )
    
    print("\n" + "="*80)
    print("ECO GENERATION COMPLETE")
    print("="*80)
    print(f"  Placement map: {placement_map_file}")
    print(f"  Final Verilog: {final_verilog_file}")
    print(f"  CTS buffers: {len(cts_tree.get('used_buffers', []))}")
    print(f"  Tie cells used: {len(tie_cell_assignments)}")
    print(f"  Unused cells tied off: {len(unused_logic_cells)}")
    print(f"  Total cells in map: {len(placement) + total_unused}")
    print("="*80)


if __name__ == '__main__':
    main()

