import random
import math
import sys
import os
import json
from pathlib import Path
from typing import Dict, List, Tuple, Set, Any, Optional

# Setup paths to import from parent directory
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, parent_dir)

# Import placer and design parser
import placer
import yaml
from parse_design import build_nets_by_cell, parse_design

def schedule_temp(T, alpha): #alpha is the cooling rate
    return T * alpha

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

def build_valid_types_by_position(slots_by_type: Dict[str, List[Dict[str, Any]]]) -> Dict[Tuple[float, float], Set[str]]:
    """
    Build a mapping from (x, y) position to set of valid cell types at that position.
    
    Args:
        slots_by_type: Dictionary {cell_type: [list of slot dicts]} from load_fabric_slots
    
    Returns:
        Dictionary {(x, y): set of valid cell types}
    """
    valid_types_by_position = {}
    
    # Iterate through all slots
    for cell_type, slots in slots_by_type.items():
        for slot in slots:
            pos = (slot['x'], slot['y'])
            if pos not in valid_types_by_position:
                valid_types_by_position[pos] = set()
            valid_types_by_position[pos].add(cell_type)
    
    return valid_types_by_position

def wire_length(placement, nets_by_cell):
    """Calculate total Half-Perimeter Wire Length (HPWL) for all nets."""
    total_wl = 0
    all_nets = set()
    
    # Collect all unique nets
    for cell_nets in nets_by_cell.values():
        for net in cell_nets:
            all_nets.add(tuple(net))
    
    # Calculate HPWL for each net
    for net in all_nets:
        # Get positions of all cells in this net that are in placement
        xs = []
        ys = []
        for cell in net:
            if cell in placement:
                xs.append(placement[cell][0])
                ys.append(placement[cell][1])
        
        if xs and ys:  # Only if we have at least one cell
            hpwl = max(xs) - min(xs) + max(ys) - min(ys)
            total_wl += hpwl
    
    return total_wl

def normalize_nets_to_tuples(nets_by_cell):
    """
    Pre-convert all nets in nets_by_cell to tuples for faster lookups.
    This avoids repeated tuple conversions in delta_wire_length.
    """
    normalized = {}
    for cell, nets in nets_by_cell.items():
        normalized[cell] = [tuple(net) if not isinstance(net, tuple) else net for net in nets]
    return normalized


def delta_wire_length(placement, nets_by_cell, cell1, cell2):
    """
    Calculate change in wire length (HPWL) if cell1 and cell2 are swapped.
    Optimized to minimize list building and iterations.
    Assumes nets_by_cell contains tuples (use normalize_nets_to_tuples first).
    """
    delta = 0

    # Get positions of cell1 and cell2 once (avoid repeated lookups)
    cell1_pos = placement[cell1]
    cell2_pos = placement[cell2]
    cell1_x, cell1_y = cell1_pos[0], cell1_pos[1]
    cell2_x, cell2_y = cell2_pos[0], cell2_pos[1]

    # Collect affected nets (nets are already tuples, so we can use them directly)
    affected_nets = set()
    for net in nets_by_cell.get(cell1, []):
        affected_nets.add(net if isinstance(net, tuple) else tuple(net))
    for net in nets_by_cell.get(cell2, []):
        affected_nets.add(net if isinstance(net, tuple) else tuple(net))

    for net in affected_nets:
        # Calculate current HPWL in one pass (optimized)
        xs = []
        ys = []
        for c in net:
            pos = placement[c]
            xs.append(pos[0])
            ys.append(pos[1])
        
        hpwl_before = max(xs) - min(xs) + max(ys) - min(ys)

        # Calculate HPWL after swap in one pass (optimized)
        xs_swapped = []
        ys_swapped = []
        for c in net:
            if c == cell1:
                xs_swapped.append(cell2_x)
                ys_swapped.append(cell2_y)
            elif c == cell2:
                xs_swapped.append(cell1_x)
                ys_swapped.append(cell1_y)
            else:
                pos = placement[c]
                xs_swapped.append(pos[0])
                ys_swapped.append(pos[1])

        hpwl_after = max(xs_swapped) - min(xs_swapped) + max(ys_swapped) - min(ys_swapped)
        delta += (hpwl_after - hpwl_before)

    return delta



class SpatialGrid:
    """
    Spatial grid data structure for fast cell lookup by position.
    Divides the die into a grid and indexes cells by their grid cell.
    Provides O(1) to O(k) lookup where k = average cells per grid cell.
    """
    def __init__(self, placement: Dict, grid_size: int = 30):
        """
        Initialize spatial grid from placement.
        
        Args:
            placement: Dictionary {cell_name: (x, y)}
            grid_size: Number of grid cells per dimension (default: 30)
        """
        self.placement = placement
        self.grid_size = grid_size
        
        # Calculate die bounds
        xs = [p[0] for p in placement.values()]
        ys = [p[1] for p in placement.values()]
        self.min_x = min(xs) if xs else 0
        self.max_x = max(xs) if xs else 1
        self.min_y = min(ys) if ys else 0
        self.max_y = max(ys) if ys else 1
        
        # Calculate grid cell dimensions
        self.die_width = self.max_x - self.min_x
        self.die_height = self.max_y - self.min_y
        
        # Avoid division by zero
        if self.die_width <= 0:
            self.die_width = 1.0
        if self.die_height <= 0:
            self.die_height = 1.0
        
        self.cell_width = self.die_width / grid_size
        self.cell_height = self.die_height / grid_size
        
        # Initialize grid: grid[i][j] = list of cell names in that grid cell
        self.grid = [[[] for _ in range(grid_size)] for _ in range(grid_size)]
        
        # Map cell to its grid position for fast updates
        self.cell_to_grid = {}
        
        # Populate grid
        for cell_name, (x, y) in placement.items():
            self._add_cell(cell_name, x, y)
    
    def _get_grid_coords(self, x: float, y: float) -> Tuple[int, int]:
        """Convert (x, y) position to grid coordinates."""
        # Normalize to [0, 1] range
        norm_x = (x - self.min_x) / self.die_width
        norm_y = (y - self.min_y) / self.die_height
        
        # Clamp to valid grid indices
        grid_x = max(0, min(self.grid_size - 1, int(norm_x * self.grid_size)))
        grid_y = max(0, min(self.grid_size - 1, int(norm_y * self.grid_size)))
        
        return grid_x, grid_y
    
    def _add_cell(self, cell_name: str, x: float, y: float):
        """Add a cell to the grid."""
        grid_x, grid_y = self._get_grid_coords(x, y)
        self.grid[grid_x][grid_y].append(cell_name)
        self.cell_to_grid[cell_name] = (grid_x, grid_y)
    
    def _remove_cell(self, cell_name: str):
        """Remove a cell from the grid."""
        if cell_name in self.cell_to_grid:
            grid_x, grid_y = self.cell_to_grid[cell_name]
            if cell_name in self.grid[grid_x][grid_y]:
                self.grid[grid_x][grid_y].remove(cell_name)
            del self.cell_to_grid[cell_name]
    
    def update_cell(self, cell_name: str, x: float, y: float):
        """Update cell position in grid (for swaps)."""
        self._remove_cell(cell_name)
        self._add_cell(cell_name, x, y)
    
    def get_cells_in_radius(self, center_x: float, center_y: float, 
                           radius: float, exclude_cell: str = None) -> List[str]:
        """
        Get all cells within radius distance from center point.
        Uses grid to only check nearby grid cells.
        """
        candidates = []
        radius_sq = radius * radius
        
        # Determine which grid cells to check
        # We need to check all grid cells that could contain cells within radius
        grid_radius = int(math.ceil(radius / min(self.cell_width, self.cell_height))) + 1
        
        center_gx, center_gy = self._get_grid_coords(center_x, center_y)
        
        # Check nearby grid cells
        for dx in range(-grid_radius, grid_radius + 1):
            for dy in range(-grid_radius, grid_radius + 1):
                gx = center_gx + dx
                gy = center_gy + dy
                
                # Bounds check
                if 0 <= gx < self.grid_size and 0 <= gy < self.grid_size:
                    # Check all cells in this grid cell
                    for cell_name in self.grid[gx][gy]:
                        if cell_name == exclude_cell:
                            continue
                        
                        # Get actual position and check distance
                        cell_x, cell_y = self.placement[cell_name]
                        dx_actual = cell_x - center_x
                        dy_actual = cell_y - center_y
                        dist_sq = dx_actual * dx_actual + dy_actual * dy_actual
                        
                        if dist_sq <= radius_sq:
                            candidates.append(cell_name)
        
        return candidates
    
    def get_cells_in_window(self, center_x: float, center_y: float,
                           window_size: float, exclude_cell: str = None) -> List[str]:
        """
        Get all cells within a rectangular window around center point.
        Uses grid to only check relevant grid cells.
        """
        candidates = []
        
        half_window = window_size / 2
        x_min = center_x - half_window
        x_max = center_x + half_window
        y_min = center_y - half_window
        y_max = center_y + half_window
        
        # Determine which grid cells to check
        min_gx, min_gy = self._get_grid_coords(x_min, y_min)
        max_gx, max_gy = self._get_grid_coords(x_max, y_max)
        
        # Check all grid cells that overlap with the window
        for gx in range(min_gx, max_gx + 1):
            for gy in range(min_gy, max_gy + 1):
                if 0 <= gx < self.grid_size and 0 <= gy < self.grid_size:
                    # Check all cells in this grid cell
                    for cell_name in self.grid[gx][gy]:
                        if cell_name == exclude_cell:
                            continue
                        
                        # Get actual position and check bounds
                        cell_x, cell_y = self.placement[cell_name]
                        if x_min <= cell_x <= x_max and y_min <= cell_y <= y_max:
                            candidates.append(cell_name)
        
        return candidates


def swap_cells(placement, cell1, cell2, spatial_grid=None, 
               valid_types_by_position=None, cell_types=None): 
    """
    Swap two cells in placement. Optionally update spatial grid if provided.
    
    Args:
        placement: Dictionary {cell_name: (x, y)}
        cell1, cell2: Cell names to swap
        spatial_grid: Optional SpatialGrid object to update
        valid_types_by_position: Optional dict {(x, y): set of valid cell types}
        cell_types: Optional dict {cell_name: cell_type} for type checking
    
    Returns:
        bool: True if swap was performed, False if swap was rejected due to type incompatibility
    """
    # Get current positions
    cell1_pos = placement[cell1]
    cell2_pos = placement[cell2]
    cell1_x, cell1_y = cell1_pos[0], cell1_pos[1]
    cell2_x, cell2_y = cell2_pos[0], cell2_pos[1]
    
    # Check type compatibility if validation data is provided
    if valid_types_by_position is not None and cell_types is not None:
        # Check if cell1's type is compatible with cell2's position
        pos2 = (cell2_x, cell2_y)
        if pos2 in valid_types_by_position:
            cell1_type = cell_types.get(cell1)
            if cell1_type and cell1_type not in valid_types_by_position[pos2]:
                return False  # Reject swap: cell1 type incompatible with cell2's position
        # Note: If pos2 is not in mapping, we allow the swap (position exists but no type constraint)
        
        # Check if cell2's type is compatible with cell1's position
        pos1 = (cell1_x, cell1_y)
        if pos1 in valid_types_by_position:
            cell2_type = cell_types.get(cell2)
            if cell2_type and cell2_type not in valid_types_by_position[pos1]:
                return False  # Reject swap: cell2 type incompatible with cell1's position
        # Note: If pos1 is not in mapping, we allow the swap (position exists but no type constraint)
    
    # Perform swap
    placement[cell1], placement[cell2] = placement[cell2], placement[cell1]
    
    # Update spatial grid if provided
    if spatial_grid is not None:
        cell1_x_new, cell1_y_new = placement[cell1]
        cell2_x_new, cell2_y_new = placement[cell2]
        spatial_grid.update_cell(cell1, cell1_x_new, cell1_y_new)
        spatial_grid.update_cell(cell2, cell2_x_new, cell2_y_new)
    
    return True  # Swap successful



def simulated_annealing(placement, nets_by_cell, verbose=True,
                       T_initial=100000, T_final=0.01, alpha=0.98,
                       moves_per_temp=None, P_refine=0.7, P_explore=0.3,
                       W_initial=None, beta=1.0, D_refine=None,
                       valid_types_by_position=None, cell_types=None):
    # Validate probabilities
    if abs(P_refine + P_explore - 1.0) > 0.001:
        if verbose:
            print(f"Warning: P_refine ({P_refine}) + P_explore ({P_explore}) != 1.0, normalizing...")
        total = P_refine + P_explore
        P_refine = P_refine / total
        P_explore = P_explore / total
    
    # --- Configuration ---
    T = T_initial
    
    # Set default moves_per_temp if not provided
    if moves_per_temp is None:
        moves_per_temp = max(10, len(placement) // 5)
    
    # --- Hybrid Move Set Parameters ---
    p_refine = P_refine      # Probability of "Refine" (local) move
    p_explore = P_explore    # Probability of "Explore" (windowed) move
    
    # Pre-convert nets to tuples for faster lookups (optimization)
    nets_by_cell = normalize_nets_to_tuples(nets_by_cell)
    
    cell_list = list(placement.keys())
    
    # Calculate initial layout bounds to determine window and refine distances
    xs = [p[0] for p in placement.values()]
    ys = [p[1] for p in placement.values()]
    width = max(xs) - min(xs)
    height = max(ys) - min(ys)
    die_size = max(width, height)
    
    # Set initial window size for Explore moves (default: 50% of die size)
    if W_initial is None:
        W_initial = die_size * 0.5
    
    # Set refine distance for Refine moves (default: 5% of die size, min 50 μm)
    if D_refine is None:
        D_refine = max(50.0, die_size * 0.05)
    
    # Initialize current window size (for Explore moves)
    current_window = W_initial
    
    # Pre-compute squared distances to avoid sqrt() in loops (optimization)
    D_refine_sq = D_refine * D_refine
    extended_dist_sq = (D_refine * 1.5) ** 2
    
    # Initialize spatial grid for fast cell lookup (optimization)
    # Grid size: use ~30 cells per dimension for good balance
    grid_size = min(50, max(20, int(math.sqrt(len(placement)))))
    spatial_grid = SpatialGrid(placement, grid_size=grid_size)
    
    if verbose:
        print(f"  Spatial grid: {grid_size}x{grid_size} (optimized cell selection)")
    
    iteration = 0
    last_progress_update = 0
    progress_interval = 50
    
    # Print SA parameters if verbose
    if verbose:
        print(f"\nSimulated Annealing Parameters:")
        print(f"  T_initial: {T_initial:.2f}")
        print(f"  T_final: {T_final:.2f}")
        print(f"  alpha (cooling rate): {alpha:.3f}")
        print(f"  moves_per_temp (N): {moves_per_temp}")
        print(f"  P_refine: {P_refine:.1%} (local swaps)")
        print(f"  P_explore: {P_explore:.1%} (windowed swaps)")
        print(f"  W_initial (explore window): {W_initial:.2f} μm ({100*W_initial/die_size:.1f}% of die)")
        print(f"  D_refine (refine distance): {D_refine:.2f} μm ({100*D_refine/die_size:.1f}% of die)")
        print(f"  beta (window cooling): {beta:.2f}")
        print(f"  Window decay: W = W_initial * (T/T_initial)^{beta}")
        print()

    while T > T_final:
        iteration += 1
        
        # Update exploration window size based on temperature (for Explore moves)
        # Window shrinks as temperature decreases: W = W_initial * (T/T_initial)^beta
        temp_ratio = T / T_initial
        current_window = W_initial * (temp_ratio ** beta)
        
        # Ensure minimum window size (at least 5% of initial)
        min_window = W_initial * 0.05
        current_window = max(current_window, min_window)

        for _ in range(moves_per_temp):
            cell1 = random.choice(cell_list)
            cell2 = None
            
            # --- Hybrid Move Logic ---
            is_refine_move = random.random() < p_refine

            if is_refine_move:
                # REFINE: Local Swap (small distance, no window)
                # Find a cell2 physically close to cell1 within D_refine distance
                c1_x, c1_y = placement[cell1]
                
                # Use spatial grid for fast lookup (O(k) instead of O(N))
                nearby_cells = spatial_grid.get_cells_in_radius(c1_x, c1_y, D_refine, exclude_cell=cell1)
                
                # Select from nearby cells if any found
                if nearby_cells:
                    cell2 = random.choice(nearby_cells)
                else:
                    # Fallback: If no cells within D_refine, try slightly larger distance
                    extended_nearby = spatial_grid.get_cells_in_radius(c1_x, c1_y, D_refine * 1.5, exclude_cell=cell1)
                    
                    if extended_nearby:
                        cell2 = random.choice(extended_nearby)
                    else:
                        # Last resort: pick any other cell (should be rare)
                        other_cells = [c for c in cell_list if c != cell1]
                        cell2 = random.choice(other_cells) if other_cells else cell1
            
            else:
                # EXPLORE: Windowed Swap (uses W_initial window that shrinks with temperature)
                # Find a cell2 within the current_window around cell1
                c1_x, c1_y = placement[cell1]
                
                # Use spatial grid for fast window lookup (O(k) instead of O(N))
                window_cells = spatial_grid.get_cells_in_window(c1_x, c1_y, current_window, exclude_cell=cell1)
                
                # Select from window cells if any found
                if window_cells:
                    cell2 = random.choice(window_cells)
                else:
                    # Fallback: If window is empty, try slightly larger window
                    extended_window = current_window * 1.5
                    extended_window_cells = spatial_grid.get_cells_in_window(c1_x, c1_y, extended_window, exclude_cell=cell1)
                    
                    if extended_window_cells:
                        cell2 = random.choice(extended_window_cells)
                    else:
                        # Last resort: pick any other cell (should be rare)
                        other_cells = [c for c in cell_list if c != cell1]
                        cell2 = random.choice(other_cells) if other_cells else cell1

            # Ensure we didn't pick the same cell (safety check)
            if cell1 == cell2:
                continue

            # --- Calculate Cost & Accept/Reject ---
            wire_change = delta_wire_length(placement, nets_by_cell, cell1, cell2)

            if wire_change < 0:
                # Always accept improving moves (if type-compatible)
                swap_success = swap_cells(placement, cell1, cell2, spatial_grid,
                                         valid_types_by_position, cell_types)
                if not swap_success:
                    # Type incompatibility - skip this move
                    continue
            else:
                p = math.exp(-wire_change / T)
                if random.random() < p:
                    # Accept non-improving move probabilistically (if type-compatible)
                    swap_success = swap_cells(placement, cell1, cell2, spatial_grid,
                                             valid_types_by_position, cell_types)
                    if not swap_success:
                        # Type incompatibility - skip this move
                        continue

        T *= alpha
        
        # Progress Update
        if verbose and (iteration - last_progress_update >= progress_interval * 10 or T <= T_final):
            if T <= T_final:
                progress_pct = 100.0
            else:
                temp_ratio = math.log(T / T_final) / math.log(T_initial / T_final)
                progress_pct = (1.0 - temp_ratio) * 100
            
            print(f"  Iteration {iteration:4d} | Temperature: {T:8.2f} | Explore Window: {current_window:6.1f} μm | Progress: {progress_pct:5.1f}%", end='\r')
            last_progress_update = iteration
    
    if verbose:
        print() 

    return placement


def export_placement(placement, output_file, design_name=None):
    """
    Export placement to JSON file.
    
    Args:
        placement: Dictionary {cell_name: (x, y)}
        output_file: Path to output JSON file
        design_name: Optional design name for metadata
    """
    # Convert placement format for export
    export_data = {
        "metadata": {
            "design": design_name or "unknown",
            "total_cells": len(placement),
            "format": "simulated_annealing_placement",
            "units": "micrometers"
        },
        "placement": {}
    }
    
    # Convert tuples to dicts for JSON serialization
    for cell_name, (x, y) in placement.items():
        export_data["placement"][cell_name] = {
            "x": x,
            "y": y
        }
    
    # Write to file
    output_file = Path(output_file)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_file, 'w') as f:
        json.dump(export_data, f, indent=2)
    
    return output_file


if __name__ == '__main__':
    # Run placer to generate placement
    design_name = 'arith'
    
    # Change to parent directory so placer can find fabric/ and designs/ folders
    original_cwd = os.getcwd()
    os.chdir(parent_dir)
    
    # Set sys.argv so placer.main() can read the design name
    original_argv = sys.argv
    sys.argv = ['placer.py', design_name]
    placer.main()  # This sets the global arith_map variable
    sys.argv = original_argv  # Restore original argv
    
    # Get the placement from placer
    placement_dict = placer.arith_map
    
    # Convert placement format from {cell_name: {'x': ..., 'y': ...}} to {cell_name: (x, y)}
    placement = {cell_name: (info['x'], info['y']) for cell_name, info in placement_dict.items()}
    
    # Parse design to get logical_db for building nets_by_cell
    # Note: We're still in parent_dir from the placer.main() call above
    design_file = Path('designs') / f'{design_name}_mapped.json'
    logical_db, netlist_graph = parse_design(design_file)
    
    # Build nets_by_cell structure
    nets_by_cell = build_nets_by_cell(logical_db)
    
    # Build cell_types mapping: {cell_name: cell_type}
    cell_types = {cell_name: cell.cell_type for cell_name, cell in logical_db.cells.items()}
    
    # Load fabric data to build valid_types_by_position mapping
    fabric_dir = Path('fabric')
    fabric_path = fabric_dir / 'fabric.yaml'
    fabric_cells_path = fabric_dir / 'fabric_cells.yaml'
    
    fabric_metadata = load_yaml(fabric_path)
    fabric_cells_data = load_yaml(fabric_cells_path)
    
    # Load fabric slots using placer function
    slots_by_type = placer.load_fabric_slots(fabric_cells_data, fabric_metadata)
    
    # Build valid_types_by_position mapping: {(x, y): set of valid cell types}
    valid_types_by_position = build_valid_types_by_position(slots_by_type)
    
    # Restore original working directory
    os.chdir(original_cwd)
    
    # Calculate initial wire length
    initial_wl = wire_length(placement, nets_by_cell)
    print(f"\n{'='*80}")
    print("SIMULATED ANNEALING OPTIMIZATION")
    print(f"{'='*80}")
    print(f"Design: {design_name}")
    print(f"Total cells: {len(placement)}")
    # Count unique nets
    all_nets = set()
    for cell_nets in nets_by_cell.values():
        for net in cell_nets:
            all_nets.add(tuple(net))
    print(f"Total nets: {len(all_nets)}")
    print(f"\nInitial wire length (HPWL): {initial_wl:,.2f} μm")
    print(f"\nRunning simulated annealing...")
    print("  (This may take a while depending on the design size)")
    
    # Run simulated annealing on the placement with type constraints
    final_placement = simulated_annealing(placement, nets_by_cell,
                                         valid_types_by_position=valid_types_by_position,
                                         cell_types=cell_types)
    
    # Calculate final wire length
    final_wl = wire_length(final_placement, nets_by_cell)
    improvement = ((initial_wl - final_wl) / initial_wl) * 100 if initial_wl > 0 else 0
    
    # Print results
    print(f"\n{'='*80}")
    print("OPTIMIZATION RESULTS")
    print(f"{'='*80}")
    print(f"Initial wire length:  {initial_wl:>15,.2f} μm")
    print(f"Final Total HPWL:     {final_wl:>15,.2f} μm")
    print(f"Improvement:          {improvement:>14.2f}%")
    print(f"Wire length saved:    {(initial_wl - final_wl):>15,.2f} μm")
    
    # Warn if result is worse
    if improvement < 0:
        print(f"\nWARNING: Optimization made placement worse!")
        print(f"   This can happen if:")
        print(f"   - Initial placement is already very good")
        print(f"   - Not enough iterations or moves per temperature")
        print(f"   - Temperature cools too quickly")
        print(f"   - Random swaps are disrupting good placement")
        print(f"   Consider:")
        print(f"   - Increasing moves_per_temp")
        print(f"   - Using slower cooling (higher alpha, e.g., 0.99)")
        print(f"   - Running multiple times and keeping best result")
    elif improvement > 0:
        print(f"\n Optimization successful! Wire length reduced by {abs(improvement):.2f}%")
    else:
        print(f"\nNo significant change in wire length")
    
    print(f"\nTotal cells placed: {len(final_placement)}")
    
    # Show placement statistics
    if final_placement:
        xs = [pos[0] for pos in final_placement.values()]
        ys = [pos[1] for pos in final_placement.values()]
        print(f"\nPlacement bounds:")
        print(f"  X: {min(xs):.2f} to {max(xs):.2f} μm (span: {max(xs) - min(xs):.2f} μm)")
        print(f"  Y: {min(ys):.2f} to {max(ys):.2f} μm (span: {max(ys) - min(ys):.2f} μm)")
    
    # Export placement to file
    output_dir = Path(parent_dir) / 'build' / design_name
    output_file = output_dir / f'{design_name}_simulated_annealing_placement.json'
    
    try:
        exported_path = export_placement(final_placement, output_file, design_name)
        print(f"\n{'='*80}")
        print("Optimization complete!")
        print(f"{'='*80}")
        print(f"\nPlacement exported to: {exported_path}")
        print(f"  File size: {exported_path.stat().st_size / 1024:.2f} KB")
    except Exception as e:
        print(f"\n{'='*80}")
        print("Optimization complete!")
        print(f"{'='*80}")
        print(f"\n Warning: Could not export placement to file: {e}")
        print("   Placement data is still available in the 'final_placement' variable.")
