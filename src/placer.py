#!/usr/bin/env python3
"""
Phase 2 Placer - I/O-Driven Seed & Grow Algorithm

This implements a two-stage placement algorithm:
1. Seed: Place cells connected to I/O pins at nearest valid fabric slots
2. Grow: Iteratively place most-connected unplaced cells at barycenter of placed neighbors

Usage: python placer.py <design_name>
Example: python placer.py 6502
"""

import sys
import os
import math
from pathlib import Path
from typing import Dict, List, Tuple, Set, Any, Optional
import yaml

# Import design parser and helper functions
# parse_design.py is in the parent directory (Structured_ASIC/)
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, parent_dir)
from parse_design import (
    parse_design, 
    LogicalDb,
    get_cell_input_port_to_nets,
    get_cell_output_port_to_nets
)


def load_yaml(file_path: Path) -> Dict[str, Any]:
    """Load a YAML file and return its contents as a dictionary"""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f)
    except FileNotFoundError:
        print(f"Error: Can't find {file_path}", file=sys.stderr)
        sys.exit(1)
    except yaml.YAMLError as e:
        print(f"Error: Problem reading {file_path}: {e}", file=sys.stderr)
        sys.exit(1)


def build_template_to_celltype_map(tile_definition: Dict[str, Any]) -> Dict[str, str]:
    """
    Build a mapping from template names (like "R0_NAND_0") to cell types (like "sky130_fd_sc_hd__nand2_2").
    
    This is needed because fabric_cells.yaml uses template names, but we need to match them
    to actual cell types from the design.
    """
    template_map = {}
    cells = tile_definition.get('cells', [])
    
    # Each cell template has a template_name and a cell_type
    for cell_template in cells:
        template_name = cell_template.get('template_name', '')
        cell_type = cell_template.get('cell_type', '')
        if template_name and cell_type:
            template_map[template_name] = cell_type
    
    return template_map


def infer_cell_type_from_name(template_name: str) -> str:
    """
    If a template name isn't in the mapping, try to infer the cell type from the name.
    This is a fallback for cases where the template map might be incomplete.
    """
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


def load_fabric_slots(fabric_cells_data: Dict[str, Any], 
                      fabric_metadata: Dict[str, Any]) -> Dict[str, List[Dict[str, Any]]]:
    """
    Load all fabric slots and organize them by cell type.
    
    Returns: {cell_type: [list of slot dictionaries]}
    Each slot dict contains: {'name': slot_name, 'x': x_pos, 'y': y_pos, 'cell_type': type}
    
    This gives us all available physical locations where we can place logical cells.
    """
    # Handle nested YAML structure
    if 'fabric_cells_by_tile' in fabric_cells_data:
        data = fabric_cells_data['fabric_cells_by_tile']
    else:
        data = fabric_cells_data
    
    tiles = data.get('tiles', {})
    tile_definition = fabric_metadata.get('tile_definition', {})
    template_map = build_template_to_celltype_map(tile_definition)
    
    # Organize slots by cell type: {cell_type: [slots]}
    slots_by_type = {}
    
    # Iterate through all tiles and all cells in each tile
    for tile_name, tile_data in tiles.items():
        cells = tile_data.get('cells', [])
        
        for cell in cells:
            cell_name = cell.get('name', '')
            x = cell.get('x', 0.0)  # Position in microns
            y = cell.get('y', 0.0)
            
            # Extract template name from cell name (e.g., "T0Y0__R0_NAND_0" -> "R0_NAND_0")
            if '__' in cell_name:
                template_name = cell_name.split('__', 1)[1]
            else:
                template_name = cell_name
            
            # Look up the actual cell type for this template
            cell_type = template_map.get(template_name, '')
            
            # If not found, try to infer from name
            if not cell_type:
                cell_type = infer_cell_type_from_name(template_name)
            
            # Only process if we found a valid cell type
            if cell_type:
                # Initialize list for this cell type if needed
                if cell_type not in slots_by_type:
                    slots_by_type[cell_type] = []
                
                # Add this slot to the list for its cell type
                slots_by_type[cell_type].append({
                    'name': cell_name,
                    'x': x,
                    'y': y,
                    'cell_type': cell_type
                })
    
    return slots_by_type


def load_pin_positions(pins_data: Dict[str, Any]) -> Dict[str, Tuple[float, float]]:
    """
    Extract I/O pin positions from pins.yaml.
    
    Returns: {pin_name: (x, y)} - Dictionary mapping pin names to their (x, y) positions in microns.
    
    We need this to find the nearest fabric slot to each I/O pin during the seed phase.
    """
    pin_placement = pins_data.get('pin_placement', {})
    pins_list = pin_placement.get('pins', [])
    
    pin_positions = {}
    
    for pin in pins_list:
        pin_name = pin.get('name', '')
        x = pin.get('x_um', 0.0)
        y = pin.get('y_um', 0.0)
        
        if pin_name:
            pin_positions[pin_name] = (x, y)
    
    return pin_positions


def find_io_connected_cells(logical_db: LogicalDb) -> Set[str]:
    """
    Find all logical cells that are directly connected to I/O pins (top-level ports).
    
    Uses the helper functions from parse_design to avoid reimplementing connection logic.
    A cell is I/O-connected if any of its output nets touch a top-level load, or any of
    its input nets are driven by a top-level driver.
    """
    io_connected = set()
    
    for cell_name in logical_db.cells.keys():
        # Check output nets -> do any loads include top_level?
        output_ports = get_cell_output_port_to_nets(cell_name, logical_db)
        for net_ids in output_ports.values():
            for net_id in net_ids:
                net = logical_db.nets[net_id]
                if any(load_cell_name == 'top_level' for load_cell_name, _ in net.loads):
                    io_connected.add(cell_name)
                    break
            if cell_name in io_connected:
                break
        
        if cell_name in io_connected:
            continue
        
        # Check input nets -> is driver top_level?
        input_ports = get_cell_input_port_to_nets(cell_name, logical_db)
        for net_ids in input_ports.values():
            for net_id in net_ids:
                net = logical_db.nets[net_id]
                if net.driver and net.driver[0] == 'top_level':
                    io_connected.add(cell_name)
                    break
            if cell_name in io_connected:
                break
    
    return io_connected


def get_pins_for_cell(cell_name: str, logical_db: LogicalDb) -> List[str]:
    """
    Find which I/O pins a cell is connected to using helper functions.
    
    Returns: List of pin names that this cell connects to.
    This helps us determine which pin position to use when placing the cell.
    """
    connected_pins = set()
    
    # Outputs: look for nets whose loads include a top-level port
    output_ports = get_cell_output_port_to_nets(cell_name, logical_db)
    for net_ids in output_ports.values():
        for net_id in net_ids:
            net = logical_db.nets[net_id]
            for load_cell_name, port_name in net.loads:
                if load_cell_name == 'top_level':
                    connected_pins.add(port_name)
    
    # Inputs: look for nets whose driver is a top-level port
    input_ports = get_cell_input_port_to_nets(cell_name, logical_db)
    for net_ids in input_ports.values():
        for net_id in net_ids:
            net = logical_db.nets[net_id]
            if net.driver and net.driver[0] == 'top_level':
                connected_pins.add(net.driver[1])
    
    return list(connected_pins)


def calculate_distance(x1: float, y1: float, x2: float, y2: float) -> float:
    """
    Calculate Euclidean distance between two points.
    
    This is used to find the nearest fabric slot to a pin position or barycenter.
    """
    return math.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2)


def find_nearest_slot(target_x: float, target_y: float, 
                      available_slots: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """
    Find the nearest available slot to a target position.
    
    Args:
        target_x, target_y: Target position (e.g., pin position or barycenter)
        available_slots: List of slot dictionaries with 'x', 'y', 'name' keys
    
    Returns: The nearest slot dictionary, or None if no slots available.
    """
    if not available_slots:
        return None
    
    # Calculate distance to each slot and find minimum
    nearest_slot = None
    min_distance = float('inf')
    
    for slot in available_slots:
        distance = calculate_distance(target_x, target_y, slot['x'], slot['y'])
        if distance < min_distance:
            min_distance = distance
            nearest_slot = slot
    
    return nearest_slot


def get_neighbors(cell_name: str, logical_db: LogicalDb, 
                  placement: Dict[str, Dict[str, Any]]) -> List[str]:
    """
    Find all neighbor cells that are already placed using the helper functions.
    
    Neighbors are cells that share a net with this cell (either as driver or load).
    """
    neighbors = set()
    
    # Outputs: check loads of nets driven by this cell
    output_ports = get_cell_output_port_to_nets(cell_name, logical_db)
    for net_ids in output_ports.values():
        for net_id in net_ids:
            net = logical_db.nets[net_id]
            for load_cell_name, _ in net.loads:
                if load_cell_name != 'top_level' and load_cell_name in placement:
                    neighbors.add(load_cell_name)
    
    # Inputs: check drivers of nets that feed this cell
    input_ports = get_cell_input_port_to_nets(cell_name, logical_db)
    for net_ids in input_ports.values():
        for net_id in net_ids:
            net = logical_db.nets[net_id]
            if net.driver and net.driver[0] != 'top_level':
                driver_cell = net.driver[0]
                if driver_cell in placement:
                    neighbors.add(driver_cell)
    
    return list(neighbors)


def calculate_barycenter(positions: List[Tuple[float, float]]) -> Tuple[float, float]:
    """
    Calculate the barycenter (center of gravity) of a set of positions.
    
    Barycenter = average of all x coordinates, average of all y coordinates.
    
    Args:
        positions: List of (x, y) tuples
    
    Returns: (barycenter_x, barycenter_y)
    """
    if not positions:
        return (0.0, 0.0)
    
    sum_x = sum(x for x, y in positions)
    sum_y = sum(y for x, y in positions)
    count = len(positions)
    
    return (sum_x / count, sum_y / count)


def seed_phase(logical_db: LogicalDb, 
               slots_by_type: Dict[str, List[Dict[str, Any]]],
               pin_positions: Dict[str, Tuple[float, float]],
               placement: Dict[str, Dict[str, Any]],
               used_slots: Set[str]) -> Set[str]:
    """
    Phase 1: Seed - Place all cells connected to I/O pins at nearest valid fabric slots.
    
    Args:
        logical_db: Logical database with design information
        slots_by_type: Available fabric slots organized by cell type
        pin_positions: I/O pin positions {pin_name: (x, y)}
        placement: Placement dictionary to update {cell_name: {slot info}}
        used_slots: Set of used slot names to update
    
    Returns: Set of placed cell names.
    """
    print("\n=== SEED PHASE: Placing I/O-connected cells ===")
    
    # Find all cells connected to I/O pins
    io_connected_cells = find_io_connected_cells(logical_db)
    print(f"Found {len(io_connected_cells)} I/O-connected cells")
    
    placed_cells = set()
    
    # Place each I/O-connected cell
    for cell_name in io_connected_cells:
        # Get the cell type (needed to find matching fabric slots)
        cell = logical_db.cells.get(cell_name)
        if not cell:
            continue
        
        cell_type = cell.cell_type
        
        # Find which I/O pins this cell connects to
        connected_pins = get_pins_for_cell(cell_name, logical_db)
        
        if not connected_pins:
            continue
        
        # Use the first connected pin's position as target
        # (If multiple pins, we could average them, but using first is simpler)
        pin_name = connected_pins[0]
        if pin_name not in pin_positions:
            continue
        
        target_x, target_y = pin_positions[pin_name]
        
        # Get available slots of the correct type
        available_slots = slots_by_type.get(cell_type, [])
        # Filter out already used slots
        available_slots = [s for s in available_slots if s['name'] not in used_slots]
        
        if not available_slots:
            print(f"Warning: No available slots for {cell_name} (type: {cell_type})")
            continue
        
        # Find nearest slot to the pin position
        nearest_slot = find_nearest_slot(target_x, target_y, available_slots)
        
        if nearest_slot:
            # Place the cell at this slot
            placement[cell_name] = {
                'slot_name': nearest_slot['name'],
                'x': nearest_slot['x'],
                'y': nearest_slot['y'],
                'cell_type': cell_type
            }
            used_slots.add(nearest_slot['name'])
            placed_cells.add(cell_name)
            print(f"  Placed {cell_name} at {nearest_slot['name']} ({nearest_slot['x']:.2f}, {nearest_slot['y']:.2f})")
    
    print(f"Seed phase complete: {len(placed_cells)} cells placed")
    return placed_cells


def grow_phase(logical_db: LogicalDb,
               slots_by_type: Dict[str, List[Dict[str, Any]]],
               placement: Dict[str, Dict[str, Any]],
               used_slots: Set[str],
               unplaced_cells: Set[str]) -> None:
    """
    Phase 2: Grow - Iteratively place most-connected unplaced cells at barycenter of placed neighbors.
    
    Args:
        logical_db: Logical database with design information
        slots_by_type: Available fabric slots organized by cell type
        placement: Placement dictionary to update {cell_name: {slot info}}
        used_slots: Set of used slot names to update
        unplaced_cells: Set of unplaced cell names to update
    """
    print("\n=== GROW PHASE: Placing remaining cells ===")
    
    iteration = 0
    
    # Continue until all cells are placed
    while unplaced_cells:
        iteration += 1
        print(f"\nIteration {iteration}: {len(unplaced_cells)} cells remaining")
        
        # Find connectivity count for each unplaced cell
        # Connectivity = number of placed neighbors
        connectivity = {}
        
        for cell_name in unplaced_cells:
            # Get all placed neighbors of this cell
            neighbors = get_neighbors(cell_name, logical_db, placement)
            connectivity[cell_name] = len(neighbors)
        
        # If no cell has any placed neighbors, pick one arbitrarily
        # (This shouldn't happen if seed phase worked, but handle it anyway)
        if max(connectivity.values()) == 0:
            # Just pick the first unplaced cell
            next_cell = next(iter(unplaced_cells))
            print(f"  No connectivity found, placing {next_cell} arbitrarily")
        else:
            # Select the cell with maximum connectivity (most placed neighbors)
            next_cell = max(connectivity, key=connectivity.get)
            print(f"  Selected {next_cell} with {connectivity[next_cell]} placed neighbors")
        
        # Get cell type
        cell = logical_db.cells.get(next_cell)
        if not cell:
            unplaced_cells.remove(next_cell)
            continue
        
        cell_type = cell.cell_type
        
        # Get placed neighbors
        neighbors = get_neighbors(next_cell, logical_db, placement)
        
        # Calculate barycenter of placed neighbors
        if neighbors:
            # Get positions of all placed neighbors
            neighbor_positions = [
                (placement[n]['x'], placement[n]['y'])
                for n in neighbors
            ]
            target_x, target_y = calculate_barycenter(neighbor_positions)
        else:
            # No neighbors (shouldn't happen if we selected by connectivity, but handle it)
            # Place at origin or center of fabric
            target_x, target_y = 0.0, 0.0
        
        # Get available slots of the correct type
        available_slots = slots_by_type.get(cell_type, [])
        # Filter out already used slots
        available_slots = [s for s in available_slots if s['name'] not in used_slots]
        
        if not available_slots:
            print(f"  Warning: No available slots for {next_cell} (type: {cell_type})")
            unplaced_cells.remove(next_cell)
            continue
        
        # Find nearest slot to the barycenter
        nearest_slot = find_nearest_slot(target_x, target_y, available_slots)
        
        if nearest_slot:
            # Place the cell at this slot
            placement[next_cell] = {
                'slot_name': nearest_slot['name'],
                'x': nearest_slot['x'],
                'y': nearest_slot['y'],
                'cell_type': cell_type
            }
            used_slots.add(nearest_slot['name'])
            unplaced_cells.remove(next_cell)
            print(f"  Placed {next_cell} at {nearest_slot['name']} ({nearest_slot['x']:.2f}, {nearest_slot['y']:.2f})")
        else:
            # Shouldn't happen since we checked available_slots, but handle it
            print(f"  Error: Could not find slot for {next_cell}")
            unplaced_cells.remove(next_cell)
    
    print(f"\nGrow phase complete: All cells placed")


def main():
    """Main function to run the placer"""
    if len(sys.argv) < 2:
        print("Usage: python placer.py <design_name>")
        print("Example: python placer.py 6502")
        sys.exit(1)
    
    design_name = sys.argv[1]
    
    print("="*80)
    print(f"PLACER: I/O-Driven Seed & Grow Algorithm")
    print(f"Design: {design_name}")
    print("="*80)
    
    # Setup file paths
    fabric_dir = Path('fabric')
    fabric_path = fabric_dir / 'fabric.yaml'
    fabric_cells_path = fabric_dir / 'fabric_cells.yaml'
    pins_path = fabric_dir / 'pins.yaml'
    designs_dir = Path('designs')
    design_file = designs_dir / f'{design_name}_mapped.json'
    
    # Create output directory
    build_dir = Path('build')
    output_dir = build_dir / design_name
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Check if files exist
    missing_files = []
    for path, desc in [
        (fabric_path, "Fabric metadata"),
        (fabric_cells_path, "Fabric cells"),
        (pins_path, "Pins"),
        (design_file, f"{design_name} netlist")
    ]:
        if not path.exists():
            missing_files.append((path, desc))
    
    if missing_files:
        print("Error: Missing required files:")
        for path, desc in missing_files:
            print(f"  - {desc}: {path}")
        sys.exit(1)
    
    # Load fabric data
    print("\nLoading fabric data...")
    fabric_metadata = load_yaml(fabric_path)
    fabric_cells_data = load_yaml(fabric_cells_path)
    pins_data = load_yaml(pins_path)
    
    # Organize fabric slots by cell type
    slots_by_type = load_fabric_slots(fabric_cells_data, fabric_metadata)
    print(f"Loaded {sum(len(slots) for slots in slots_by_type.values()):,} fabric slots")
    print(f"  Across {len(slots_by_type)} different cell types")
    
    # Load pin positions
    pin_positions = load_pin_positions(pins_data)
    print(f"Loaded {len(pin_positions)} I/O pins")
    
    # Load design
    print(f"\nLoading design: {design_name}")
    logical_db, netlist_graph = parse_design(design_file)
    print(f"  Design has {len(logical_db.cells)} cells")
    print(f"  Design has {len(logical_db.nets)} nets")
    
    # Initialize placement tracking
    placement = {}  # {cell_name: {slot_name, x, y, cell_type}}
    used_slots = set()  # Track which fabric slots are occupied
    unplaced_cells = set(logical_db.cells.keys())  # All cells start unplaced
    
    # Phase 1: Seed - Place I/O-connected cells
    placed_in_seed = seed_phase(logical_db, slots_by_type, pin_positions, placement, used_slots)
    unplaced_cells -= placed_in_seed
    
    # Phase 2: Grow - Place remaining cells
    if unplaced_cells:
        grow_phase(logical_db, slots_by_type, placement, used_slots, unplaced_cells)
    
    # Keep placement dictionary in-memory instead of writing to disk
    global arith_map
    arith_map = placement
    
    print("\n" + "="*80)
    print("PLACEMENT COMPLETE")
    print("="*80)
    print(f"Total cells placed: {len(placement)}")
    print(f"Total fabric slots used: {len(used_slots)}")


if __name__ == '__main__':
    main()

