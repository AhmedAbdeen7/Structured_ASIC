#!/usr/bin/env python3
"""
Phase 2 Placer - I/O-Driven Seed & Grow Algorithm (OPTIMIZED)

This implements a two-stage placement algorithm:
1. Seed: Place cells connected to I/O pins at nearest valid fabric slots
2. Grow: Iteratively place most-connected unplaced cells at barycenter of placed neighbors

Optimizations:
- NumPy arrays for vectorized distance calculations
- Pandas DataFrames for efficient slot filtering and management
- Pre-computed neighbor relationships for faster lookups
- Verification functions to validate placement correctness

Usage: python placer.py <design_name>
Example: python placer.py 6502
"""

import sys
import os
import json
import time
from pathlib import Path
from typing import Dict, List, Tuple, Set, Any, Optional
import yaml

# NumPy and Pandas for optimization
import numpy as np
import pandas as pd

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


def load_fabric_slots_dataframe(fabric_cells_data: Dict[str, Any], 
                                fabric_metadata: Dict[str, Any]) -> Dict[str, pd.DataFrame]:
    """
    Load all fabric slots and organize them by cell type as Pandas DataFrames.
    
    Returns: {cell_type: DataFrame with columns ['name', 'x', 'y', 'cell_type', 'used']}
    
    This gives us all available physical locations where we can place logical cells.
    Using DataFrames allows for efficient filtering and vectorized operations.
    """
    # Handle nested YAML structure
    if 'fabric_cells_by_tile' in fabric_cells_data:
        data = fabric_cells_data['fabric_cells_by_tile']
    else:
        data = fabric_cells_data
    
    tiles = data.get('tiles', {})
    tile_definition = fabric_metadata.get('tile_definition', {})
    template_map = build_template_to_celltype_map(tile_definition)
    
    # Collect all slots in lists first (faster than appending to dict)
    slots_by_type_lists = {}
    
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
                if cell_type not in slots_by_type_lists:
                    slots_by_type_lists[cell_type] = []
                
                # Add this slot to the list for its cell type
                slots_by_type_lists[cell_type].append({
                    'name': cell_name,
                    'x': x,
                    'y': y,
                    'cell_type': cell_type
                })
    
    # Convert lists to DataFrames for efficient operations
    slots_by_type_df = {}
    for cell_type, slots_list in slots_by_type_lists.items():
        df = pd.DataFrame(slots_list)
        df['used'] = False  # Track which slots are used
        slots_by_type_df[cell_type] = df
    
    return slots_by_type_df


def load_fabric_slots(fabric_cells_data: Dict[str, Any], 
                     fabric_metadata: Dict[str, Any]) -> Dict[str, List[Dict[str, Any]]]:
    """
    Load all fabric slots and organize them by cell type as lists of dictionaries.
    
    This is a compatibility wrapper around load_fabric_slots_dataframe that converts
    DataFrames to lists for use by other scripts (e.g., simulated_annealing.py).
    
    Returns: {cell_type: [list of slot dicts with keys 'name', 'x', 'y', 'cell_type']}
    """
    slots_by_type_df = load_fabric_slots_dataframe(fabric_cells_data, fabric_metadata)
    
    # Convert DataFrames to lists of dictionaries
    slots_by_type_lists = {}
    for cell_type, df in slots_by_type_df.items():
        slots_by_type_lists[cell_type] = df.to_dict('records')
    
    return slots_by_type_lists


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


def find_nearest_slot_vectorized(target_x: float, target_y: float, 
                                  slots_df: pd.DataFrame,
                                  expected_cell_type: str) -> Optional[Tuple[Dict[str, Any], int]]:
    """
    Find the nearest available slot to a target position using vectorized NumPy operations.
    
    Args:
        target_x, target_y: Target position (e.g., pin position or barycenter)
        slots_df: DataFrame with columns ['name', 'x', 'y', 'cell_type', 'used']
        expected_cell_type: The cell type we expect all slots to have (for verification)
    
    Returns: Tuple of (slot dictionary, DataFrame index) or None if no slots available.
             The index is the original DataFrame index (not the filtered index).
    """
    # Filter to only unused slots
    available = slots_df[~slots_df['used']]
    
    if len(available) == 0:
        return None
    
    # VERIFY: All available slots have the expected cell type (only check once, not per slot)
    unique_types = available['cell_type'].unique()
    if len(unique_types) != 1:
        raise ValueError(f"ERROR: DataFrame contains multiple cell types: {unique_types}")
    if unique_types[0] != expected_cell_type:
        raise ValueError(f"ERROR: DataFrame cell type '{unique_types[0]}' doesn't match expected '{expected_cell_type}'")
    
    # Vectorized distance calculation using NumPy
    dx = available['x'].values - target_x
    dy = available['y'].values - target_y
    distances = np.sqrt(dx**2 + dy**2)
    
    # Find index of minimum distance (this is the index in the 'available' DataFrame)
    min_idx_in_available = np.argmin(distances)
    
    # Get the original DataFrame index (not the filtered index)
    slot_row = available.iloc[min_idx_in_available]
    original_idx = slot_row.name  # This is the index in the original slots_df
    
    # VERIFY: The selected slot has the correct type
    if slot_row['cell_type'] != expected_cell_type:
        raise ValueError(f"ERROR: Selected slot has wrong type: '{slot_row['cell_type']}' != '{expected_cell_type}'")
    
    slot_dict = {
        'name': slot_row['name'],
        'x': float(slot_row['x']),
        'y': float(slot_row['y']),
        'cell_type': slot_row['cell_type']
    }
    
    return (slot_dict, original_idx)


def build_neighbor_graph(logical_db: LogicalDb) -> Dict[str, Set[str]]:
    """
    Pre-compute neighbor relationships for all cells.
    
    Returns: {cell_name: set of neighbor cell names}
    
    This avoids repeated lookups during the grow phase.
    """
    neighbor_graph = {cell_name: set() for cell_name in logical_db.cells.keys()}
    
    # Build graph by iterating through all nets
    for net_id, net in logical_db.nets.items():
        # Get driver cell (if not top_level)
        driver_cell = None
        if net.driver and net.driver[0] != 'top_level':
            driver_cell = net.driver[0]
        
        # Get all load cells (excluding top_level)
        load_cells = [cell_name for cell_name, _ in net.loads if cell_name != 'top_level']
        
        # Add edges: driver connects to all loads
        if driver_cell and driver_cell in neighbor_graph:
            for load_cell in load_cells:
                if load_cell in neighbor_graph:
                    neighbor_graph[driver_cell].add(load_cell)
                    neighbor_graph[load_cell].add(driver_cell)
    
    return neighbor_graph


def get_neighbors_fast(cell_name: str, 
                       neighbor_graph: Dict[str, Set[str]],
                       placement: Dict[str, Dict[str, Any]]) -> List[str]:
    """
    Find all neighbor cells that are already placed using pre-computed graph.
    
    Neighbors are cells that share a net with this cell (either as driver or load).
    """
    neighbors = neighbor_graph.get(cell_name, set())
    # Filter to only placed neighbors
    return [n for n in neighbors if n in placement]


def calculate_barycenter_numpy(positions: List[Tuple[float, float]]) -> Tuple[float, float]:
    """
    Calculate the barycenter (center of gravity) of a set of positions using NumPy.
    
    Barycenter = average of all x coordinates, average of all y coordinates.
    
    Args:
        positions: List of (x, y) tuples
    
    Returns: (barycenter_x, barycenter_y)
    """
    if not positions:
        return (0.0, 0.0)
    
    # Convert to NumPy array for vectorized operations
    pos_array = np.array(positions)
    return (float(np.mean(pos_array[:, 0])), float(np.mean(pos_array[:, 1])))


def seed_phase(logical_db: LogicalDb, 
               slots_by_type: Dict[str, pd.DataFrame],
               pin_positions: Dict[str, Tuple[float, float]],
               placement: Dict[str, Dict[str, Any]]) -> Set[str]:
    """
    Phase 1: Seed - Place all cells connected to I/O pins at nearest valid fabric slots.
    
    Args:
        logical_db: Logical database with design information
        slots_by_type: Available fabric slots organized by cell type as DataFrames
        pin_positions: I/O pin positions {pin_name: (x, y)}
        placement: Placement dictionary to update {cell_name: {slot info}}
    
    Returns: Set of placed cell names.
    """
    print("\n=== SEED PHASE: Placing I/O-connected cells ===")
    start_time = time.time()
    
    # Find all cells connected to I/O pins
    io_connected_cells = find_io_connected_cells(logical_db)
    print(f"Found {len(io_connected_cells)} I/O-connected cells")
    
    # OPTIMIZATION: Pre-compute pin connections for all I/O cells to avoid repeated net traversals
    print("Pre-computing pin connections...")
    pin_conn_start = time.time()
    cell_to_pins = {}
    for cell_name in io_connected_cells:
        connected_pins = get_pins_for_cell(cell_name, logical_db)
        if connected_pins:
            cell_to_pins[cell_name] = connected_pins
    print(f"  Pre-computed pin connections in {time.time() - pin_conn_start:.2f}s")
    
    placed_cells = set()
    
    # Place each I/O-connected cell
    for cell_name in io_connected_cells:
        # Get the cell type (needed to find matching fabric slots)
        cell = logical_db.cells.get(cell_name)
        if not cell:
            continue
        
        cell_type = cell.cell_type
        
        # Get pre-computed pin connections (much faster than calling get_pins_for_cell each time)
        connected_pins = cell_to_pins.get(cell_name, [])
        if not connected_pins:
            continue
        
        # Use the first connected pin's position as target
        # (If multiple pins, we could average them, but using first is simpler)
        pin_name = connected_pins[0]
        if pin_name not in pin_positions:
            continue
        
        target_x, target_y = pin_positions[pin_name]
        
        # Get available slots of the correct type
        if cell_type not in slots_by_type:
            print(f"Warning: No slots available for cell type {cell_type}")
            continue
        
        slots_df = slots_by_type[cell_type]
        
        # Find nearest slot to the pin position (vectorized)
        try:
            result = find_nearest_slot_vectorized(target_x, target_y, slots_df, cell_type)
        except ValueError as e:
            print(f"ERROR in find_nearest_slot_vectorized for {cell_name}: {e}")
            continue
        
        if result is None:
            continue
        
        nearest_slot, slot_idx = result
        
        # VERIFY: Slot type matches cell type (should already be verified in find_nearest_slot_vectorized)
        if nearest_slot['cell_type'] != cell_type:
            print(f"ERROR: Type mismatch! Cell {cell_name} is {cell_type}, but slot {nearest_slot['name']} is {nearest_slot['cell_type']}")
            continue
        
        # VERIFY: Slot is not already used (shouldn't happen, but double-check)
        if slots_df.at[slot_idx, 'used']:
            print(f"ERROR: Slot {nearest_slot['name']} is already marked as used!")
            continue
        
        # Place the cell at this slot
        placement[cell_name] = {
            'slot_name': nearest_slot['name'],
            'x': nearest_slot['x'],
            'y': nearest_slot['y'],
            'cell_type': cell_type
        }
        
        # Mark slot as used in DataFrame (using the index we got directly, no lookup needed!)
        slots_by_type[cell_type].at[slot_idx, 'used'] = True
        
        placed_cells.add(cell_name)
        if len(placed_cells) % 100 == 0 or len(placed_cells) <= 10:
            print(f"  Placed {cell_name} at {nearest_slot['name']} ({nearest_slot['x']:.2f}, {nearest_slot['y']:.2f})")
    
    elapsed = time.time() - start_time
    print(f"Seed phase complete: {len(placed_cells)} cells placed in {elapsed:.2f}s")
    return placed_cells


def grow_phase(logical_db: LogicalDb,
               slots_by_type: Dict[str, pd.DataFrame],
               placement: Dict[str, Dict[str, Any]],
               unplaced_cells: Set[str],
               neighbor_graph: Dict[str, Set[str]]) -> None:
    """
    Phase 2: Grow - Iteratively place most-connected unplaced cells at barycenter of placed neighbors.
    
    Args:
        logical_db: Logical database with design information
        slots_by_type: Available fabric slots organized by cell type as DataFrames
        placement: Placement dictionary to update {cell_name: {slot info}}
        unplaced_cells: Set of unplaced cell names to update
        neighbor_graph: Pre-computed neighbor graph
    """
    print("\n=== GROW PHASE: Placing remaining cells ===")
    start_time = time.time()
    
    iteration = 0
    last_print_time = time.time()
    
    # Continue until all cells are placed
    while unplaced_cells:
        iteration += 1
        
        # Print progress every 100 iterations or every 5 seconds
        current_time = time.time()
        if iteration % 100 == 0 or (current_time - last_print_time) >= 5.0:
            print(f"Iteration {iteration}: {len(unplaced_cells)} cells remaining")
            last_print_time = current_time
        
        # Find connectivity count for each unplaced cell (vectorized where possible)
        # Connectivity = number of placed neighbors
        connectivity = {}
        
        for cell_name in unplaced_cells:
            # Get all placed neighbors of this cell (using pre-computed graph)
            neighbors = get_neighbors_fast(cell_name, neighbor_graph, placement)
            connectivity[cell_name] = len(neighbors)
        
        # If no cell has any placed neighbors, pick one arbitrarily
        # (This shouldn't happen if seed phase worked, but handle it anyway)
        if not connectivity or max(connectivity.values()) == 0:
            # Just pick the first unplaced cell
            next_cell = next(iter(unplaced_cells))
        else:
            # Select the cell with maximum connectivity (most placed neighbors)
            next_cell = max(connectivity, key=connectivity.get)
        
        # Get cell type
        cell = logical_db.cells.get(next_cell)
        if not cell:
            unplaced_cells.remove(next_cell)
            continue
        
        cell_type = cell.cell_type
        
        # Get placed neighbors
        neighbors = get_neighbors_fast(next_cell, neighbor_graph, placement)
        
        # Calculate barycenter of placed neighbors (using NumPy)
        if neighbors:
            # Get positions of all placed neighbors
            neighbor_positions = [
                (placement[n]['x'], placement[n]['y'])
                for n in neighbors
            ]
            target_x, target_y = calculate_barycenter_numpy(neighbor_positions)
        else:
            # No neighbors (shouldn't happen if we selected by connectivity, but handle it)
            # Place at origin or center of fabric
            target_x, target_y = 0.0, 0.0
        
        # Get available slots of the correct type
        if cell_type not in slots_by_type:
            print(f"  Warning: No slots available for {next_cell} (type: {cell_type})")
            unplaced_cells.remove(next_cell)
            continue
        
        slots_df = slots_by_type[cell_type]
        
        # Find nearest slot to the barycenter (vectorized)
        try:
            result = find_nearest_slot_vectorized(target_x, target_y, slots_df, cell_type)
        except ValueError as e:
            print(f"ERROR in find_nearest_slot_vectorized for {next_cell}: {e}")
            unplaced_cells.remove(next_cell)
            continue
        
        if result is None:
            print(f"  Error: Could not find slot for {next_cell}")
            unplaced_cells.remove(next_cell)
            continue
        
        nearest_slot, slot_idx = result
        
        # VERIFY: Slot type matches cell type (should already be verified in find_nearest_slot_vectorized)
        if nearest_slot['cell_type'] != cell_type:
            print(f"ERROR: Type mismatch! Cell {next_cell} is {cell_type}, but slot {nearest_slot['name']} is {nearest_slot['cell_type']}")
            unplaced_cells.remove(next_cell)
            continue
        
        # VERIFY: Slot is not already used
        if slots_df.at[slot_idx, 'used']:
            print(f"ERROR: Slot {nearest_slot['name']} is already marked as used!")
            unplaced_cells.remove(next_cell)
            continue
        
        # Place the cell at this slot
        placement[next_cell] = {
            'slot_name': nearest_slot['name'],
            'x': nearest_slot['x'],
            'y': nearest_slot['y'],
            'cell_type': cell_type
        }
        
        # Mark slot as used in DataFrame (using the index we got directly, no lookup needed!)
        slots_by_type[cell_type].at[slot_idx, 'used'] = True
        
        unplaced_cells.remove(next_cell)
    
    elapsed = time.time() - start_time
    print(f"\nGrow phase complete: All cells placed in {elapsed:.2f}s")


def verify_placement(placement: Dict[str, Dict[str, Any]], 
                     logical_db: LogicalDb,
                     slots_by_type: Dict[str, pd.DataFrame]) -> Tuple[bool, List[str]]:
    """
    Verify that the placement is correct.
    
    Checks:
    1. All cells are placed
    2. No duplicate slot assignments
    3. Cell types match slot types
    4. All slots used are valid
    
    Returns: (is_valid, list of error messages)
    """
    errors = []
    
    # Check 1: All cells are placed
    design_cells = set(logical_db.cells.keys())
    placed_cells = set(placement.keys())
    unplaced = design_cells - placed_cells
    if unplaced:
        errors.append(f"ERROR: {len(unplaced)} cells not placed: {list(unplaced)[:5]}...")
    
    # Check 2: No duplicate slot assignments
    slot_assignments = {}
    for cell_name, place_info in placement.items():
        slot_name = place_info['slot_name']
        if slot_name in slot_assignments:
            errors.append(f"ERROR: Slot {slot_name} assigned to both {slot_assignments[slot_name]} and {cell_name}")
        else:
            slot_assignments[slot_name] = cell_name
    
    # Check 3: Cell types match slot types
    for cell_name, place_info in placement.items():
        cell = logical_db.cells.get(cell_name)
        if not cell:
            errors.append(f"ERROR: Cell {cell_name} not found in logical database")
            continue
        
        expected_type = cell.cell_type
        actual_type = place_info.get('cell_type')
        slot_name = place_info['slot_name']
        
        if expected_type != actual_type:
            errors.append(f"ERROR: Cell {cell_name} type mismatch: expected {expected_type}, got {actual_type}")
        
        # Verify slot exists and has correct type
        if actual_type in slots_by_type:
            slots_df = slots_by_type[actual_type]
            if slot_name not in slots_df['name'].values:
                errors.append(f"ERROR: Slot {slot_name} not found in fabric for type {actual_type}")
    
    # Check 4: All slots are valid (already checked above, but count used slots)
    total_used = sum(len(df[df['used']]) for df in slots_by_type.values())
    if total_used != len(placement):
        errors.append(f"WARNING: Slot usage count mismatch: {total_used} slots marked used, {len(placement)} cells placed")
    
    return len(errors) == 0, errors


def save_placement(placement: Dict[str, Dict[str, Any]], 
                   output_path: Path,
                   design_name: str) -> None:
    """
    Save placement results to JSON file for inspection.
    """
    output_data = {
        'design_name': design_name,
        'total_cells': len(placement),
        'placement': placement,
        'summary': {
            'by_cell_type': {},
            'bounding_box': {
                'min_x': float('inf'),
                'max_x': float('-inf'),
                'min_y': float('inf'),
                'max_y': float('-inf')
            }
        }
    }
    
    # Count by cell type and find bounding box
    for cell_name, place_info in placement.items():
        cell_type = place_info['cell_type']
        output_data['summary']['by_cell_type'][cell_type] = \
            output_data['summary']['by_cell_type'].get(cell_type, 0) + 1
        
        x, y = place_info['x'], place_info['y']
        bbox = output_data['summary']['bounding_box']
        bbox['min_x'] = min(bbox['min_x'], x)
        bbox['max_x'] = max(bbox['max_x'], x)
        bbox['min_y'] = min(bbox['min_y'], y)
        bbox['max_y'] = max(bbox['max_y'], y)
    
    # Convert inf to None for JSON serialization
    bbox = output_data['summary']['bounding_box']
    if bbox['min_x'] == float('inf'):
        bbox['min_x'] = None
    if bbox['min_y'] == float('inf'):
        bbox['min_y'] = None
    if bbox['max_x'] == float('-inf'):
        bbox['max_x'] = None
    if bbox['max_y'] == float('-inf'):
        bbox['max_y'] = None
    
    with open(output_path, 'w') as f:
        json.dump(output_data, f, indent=2)
    
    print(f"Placement saved to: {output_path}")


def save_placement_map_text(placement: Dict[str, Dict[str, Any]], 
                            output_path: Path,
                            design_name: str) -> None:
    """
    Save placement as plain text .map file format: logical_instance_name -> physical_slot_name
    
    Format: Each line is: logical_instance_name -> physical_slot_name
    This is the standard format expected by Phase 3 and other tools.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_path, 'w') as f:
        # Write header comment
        f.write(f"# Placement map for design: {design_name}\n")
        f.write(f"# Format: logical_instance_name -> physical_slot_name\n")
        f.write(f"# Total cells: {len(placement)}\n")
        f.write(f"# Generated by placer.py\n\n")
        
        # Write mappings in sorted order for readability
        for cell_name in sorted(placement.keys()):
            place_info = placement[cell_name]
            slot_name = place_info.get('slot_name', 'UNKNOWN')
            f.write(f"{cell_name} -> {slot_name}\n")
    
    print(f"Placement map (.map) saved to: {output_path}")


def main():
    """Main function to run the placer"""
    if len(sys.argv) < 2:
        print("Usage: python placer.py <design_name> [options]")
        print("Example: python placer.py 6502")
        print("\nOptions:")
        print("  --export-analysis       Run SA experiments and export analysis")
        print("  --min-sa-improvement N  Minimum SA improvement threshold (default: 5%)")
        sys.exit(1)
    
    design_name = sys.argv[1]
    
    # Parse optional arguments
    export_analysis = '--export-analysis' in sys.argv
    min_sa_improvement = 5.0
    if '--min-sa-improvement' in sys.argv:
        try:
            idx = sys.argv.index('--min-sa-improvement')
            if idx + 1 < len(sys.argv):
                min_sa_improvement = float(sys.argv[idx + 1])
        except (ValueError, IndexError):
            pass
    total_start_time = time.time()
    
    print("="*80)
    print(f"PLACER: I/O-Driven Seed & Grow Algorithm (OPTIMIZED)")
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
    placement_output = output_dir / f'{design_name}_placement.json'
    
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
    load_start = time.time()
    fabric_metadata = load_yaml(fabric_path)
    fabric_cells_data = load_yaml(fabric_cells_path)
    pins_data = load_yaml(pins_path)
    
    # Organize fabric slots by cell type as DataFrames
    slots_by_type = load_fabric_slots_dataframe(fabric_cells_data, fabric_metadata)
    total_slots = sum(len(df) for df in slots_by_type.values())
    print(f"Loaded {total_slots:,} fabric slots")
    print(f"  Across {len(slots_by_type)} different cell types")
    print(f"  Loading took {time.time() - load_start:.2f}s")
    
    # Load pin positions
    pin_positions = load_pin_positions(pins_data)
    print(f"Loaded {len(pin_positions)} I/O pins")
    
    # Load design
    print(f"\nLoading design: {design_name}")
    design_start = time.time()
    logical_db, netlist_graph = parse_design(design_file)
    print(f"  Design has {len(logical_db.cells)} cells")
    print(f"  Design has {len(logical_db.nets)} nets")
    print(f"  Loading took {time.time() - design_start:.2f}s")
    
    # Pre-compute neighbor graph for faster lookups
    print("\nPre-computing neighbor relationships...")
    graph_start = time.time()
    neighbor_graph = build_neighbor_graph(logical_db)
    print(f"  Built neighbor graph in {time.time() - graph_start:.2f}s")
    
    # Initialize placement tracking
    placement = {}  # {cell_name: {slot_name, x, y, cell_type}}
    unplaced_cells = set(logical_db.cells.keys())  # All cells start unplaced
    
    # Phase 1: Seed - Place I/O-connected cells
    placed_in_seed = seed_phase(logical_db, slots_by_type, pin_positions, placement)
    unplaced_cells -= placed_in_seed
    
    # Phase 2: Grow - Place remaining cells
    if unplaced_cells:
        grow_phase(logical_db, slots_by_type, placement, unplaced_cells, neighbor_graph)
    
    # Verify placement
    print("\n" + "="*80)
    print("VERIFYING PLACEMENT")
    print("="*80)
    is_valid, errors = verify_placement(placement, logical_db, slots_by_type)
    
    if is_valid:
        print("✓ Placement verification PASSED")
        print(f"  All {len(placement)} cells placed correctly")
        print(f"  No duplicate slot assignments")
        print(f"  All cell types match slot types")
    else:
        print("✗ Placement verification FAILED")
        print(f"  Found {len(errors)} error(s):")
        for error in errors[:10]:  # Show first 10 errors
            print(f"    {error}")
        if len(errors) > 10:
            print(f"    ... and {len(errors) - 10} more errors")
    
    # Save placement to JSON
    save_placement(placement, placement_output, design_name)
    
    # Also save as .map file for compatibility (plain text format: logical -> physical)
    map_output = output_dir / f'{design_name}.map'
    save_placement_map_text(placement, map_output, design_name)
    
    # Set global variable for access by other scripts (e.g., simulated_annealing.py)
    # Format: {design_name}_map = {cell_name: {'x': x, 'y': y, ...}}
    var_name = f"{design_name}_map"
    setattr(sys.modules[__name__], var_name, placement)
    
    # Print summary
    total_elapsed = time.time() - total_start_time
    print("\n" + "="*80)
    print("PLACEMENT COMPLETE")
    print("="*80)
    print(f"Total cells placed: {len(placement)}")
    print(f"Total time: {total_elapsed:.2f}s")
    print(f"Average time per cell: {total_elapsed/len(placement)*1000:.2f}ms")
    print(f"Placement file: {placement_output}")
    print("="*80)
    
    # Run SA analysis if requested
    if export_analysis:
        print("\n" + "="*80)
        print("RUNNING SA ANALYSIS (--export-analysis)")
        print("="*80)
        try:
            import subprocess
            script_path = Path(parent_dir) / 'export_sa_analysis.py'
            if script_path.exists():
                cmd = [
                    sys.executable, str(script_path), design_name,
                    '--num-experiments', '15',
                    '--min-sa-improvement', str(min_sa_improvement)
                ]
                subprocess.run(cmd, cwd=parent_dir, check=True)
            else:
                print(f"Warning: export_sa_analysis.py not found at {script_path}")
                print("Run 'python export_sa_analysis.py <design>' separately.")
        except subprocess.CalledProcessError as e:
            print(f"Error running SA analysis: {e}")
        except Exception as e:
            print(f"Error: {e}")


if __name__ == '__main__':
    main()
