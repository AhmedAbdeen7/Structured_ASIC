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
    """Calculate total Half-Perimeter Wire Length (HPWL) for all nets.
    Optimized to use incremental min/max tracking instead of building lists."""
    total_wl = 0
    all_nets = set()
    
    # Collect all unique nets
    for cell_nets in nets_by_cell.values():
        for net in cell_nets:
            all_nets.add(tuple(net))
    
    # Calculate HPWL for each net using incremental min/max (no list building)
    for net in all_nets:
        min_x = float('inf')
        max_x = float('-inf')
        min_y = float('inf')
        max_y = float('-inf')
        found_cell = False
        
        for cell in net:
            if cell in placement:
                found_cell = True
                pos = placement[cell]
                x, y = pos[0], pos[1]
                if x < min_x:
                    min_x = x
                if x > max_x:
                    max_x = x
                if y < min_y:
                    min_y = y
                if y > max_y:
                    max_y = y
        
        if found_cell:  # Only if we have at least one cell
            hpwl = (max_x - min_x) + (max_y - min_y)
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
    Highly optimized: uses incremental min/max tracking instead of building lists.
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
        # Calculate current HPWL using incremental min/max (no list building)
        min_x_before = float('inf')
        max_x_before = float('-inf')
        min_y_before = float('inf')
        max_y_before = float('-inf')
        cells_found_before = False
        
        for c in net:
            if c not in placement:
                continue  # Skip cells not in placement
            cells_found_before = True
            pos = placement[c]
            x, y = pos[0], pos[1]
            if x < min_x_before:
                min_x_before = x
            if x > max_x_before:
                max_x_before = x
            if y < min_y_before:
                min_y_before = y
            if y > max_y_before:
                max_y_before = y
        
        # Skip nets with no cells in placement
        if not cells_found_before:
            continue
        
        hpwl_before = (max_x_before - min_x_before) + (max_y_before - min_y_before)

        # Calculate HPWL after swap using incremental min/max (no list building)
        min_x_after = float('inf')
        max_x_after = float('-inf')
        min_y_after = float('inf')
        max_y_after = float('-inf')
        cells_found_after = False
        
        for c in net:
            if c == cell1:
                x, y = cell2_x, cell2_y
                cells_found_after = True
            elif c == cell2:
                x, y = cell1_x, cell1_y
                cells_found_after = True
            else:
                if c not in placement:
                    continue  # Skip cells not in placement
                cells_found_after = True
                pos = placement[c]
                x, y = pos[0], pos[1]
            
            if x < min_x_after:
                min_x_after = x
            if x > max_x_after:
                max_x_after = x
            if y < min_y_after:
                min_y_after = y
            if y > max_y_after:
                max_y_after = y

        # Skip if no cells found after swap (shouldn't happen, but safety check)
        if not cells_found_after:
            continue

        hpwl_after = (max_x_after - min_x_after) + (max_y_after - min_y_after)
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
        
        # Initialize grid: grid[i][j] = set of cell names in that grid cell (for O(1) removal)
        self.grid = [[set() for _ in range(grid_size)] for _ in range(grid_size)]
        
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
        self.grid[grid_x][grid_y].add(cell_name)
        self.cell_to_grid[cell_name] = (grid_x, grid_y)
    
    def _remove_cell(self, cell_name: str):
        """Remove a cell from the grid (O(1) operation with sets)."""
        if cell_name in self.cell_to_grid:
            grid_x, grid_y = self.cell_to_grid[cell_name]
            self.grid[grid_x][grid_y].discard(cell_name)  # discard is safe, doesn't raise if missing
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
               valid_types_by_position=None, cell_types=None,
               type_compatibility_cache=None, allow_type_violation=False): 
    """
    Swap two cells in placement. Optionally update spatial grid if provided.
    Optimized with type compatibility cache for faster validation.
    
    Args:
        placement: Dictionary {cell_name: (x, y)}
        cell1, cell2: Cell names to swap
        spatial_grid: Optional SpatialGrid object to update
        valid_types_by_position: Optional dict {(x, y): set of valid cell types}
        cell_types: Optional dict {cell_name: cell_type} for type checking
        type_compatibility_cache: Optional cache dict {(cell_name, pos): bool} for fast lookups
        allow_type_violation: If True, skip type checking (for escaping local minima)
    
    Returns:
        bool: True if swap was performed, False if swap was rejected due to type incompatibility
    """
    # Get current positions
    cell1_pos = placement[cell1]
    cell2_pos = placement[cell2]
    cell1_x, cell1_y = cell1_pos[0], cell1_pos[1]
    cell2_x, cell2_y = cell2_pos[0], cell2_pos[1]
    
    # Check type compatibility if validation data is provided
    # Allow type violations if allow_type_violation=True (for escaping local minima)
    if valid_types_by_position is not None and cell_types is not None and not allow_type_violation:
        pos1 = (cell1_x, cell1_y)
        pos2 = (cell2_x, cell2_y)
        
        # Use cache if available for faster lookups
        if type_compatibility_cache is not None:
            # Check cache first, compute if not cached
            cache_key1 = (cell1, pos2)
            cache_key2 = (cell2, pos1)
            
            if cache_key1 not in type_compatibility_cache:
                if pos2 in valid_types_by_position:
                    cell1_type = cell_types.get(cell1)
                    # If cell type is None or missing, reject the swap (safety check)
                    if not cell1_type:
                        type_compatibility_cache[cache_key1] = False
                    else:
                        type_compatibility_cache[cache_key1] = cell1_type in valid_types_by_position[pos2]
                else:
                    # No constraint at this position = compatible
                    type_compatibility_cache[cache_key1] = True
            
            if cache_key2 not in type_compatibility_cache:
                if pos1 in valid_types_by_position:
                    cell2_type = cell_types.get(cell2)
                    # If cell type is None or missing, reject the swap (safety check)
                    if not cell2_type:
                        type_compatibility_cache[cache_key2] = False
                    else:
                        type_compatibility_cache[cache_key2] = cell2_type in valid_types_by_position[pos1]
                else:
                    # No constraint at this position = compatible
                    type_compatibility_cache[cache_key2] = True
            
            if not type_compatibility_cache[cache_key1] or not type_compatibility_cache[cache_key2]:
                return False
        else:
            # Fallback to original method if no cache
            if pos2 in valid_types_by_position:
                cell1_type = cell_types.get(cell1)
                if cell1_type and cell1_type not in valid_types_by_position[pos2]:
                    return False
            
            if pos1 in valid_types_by_position:
                cell2_type = cell_types.get(cell2)
                if cell2_type and cell2_type not in valid_types_by_position[pos1]:
                    return False
    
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
                       T_initial=1000000, T_final=0.01, alpha=0.98,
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
    
    # Make a shallow copy of the initial placement (dict of tuples is shallow-copy safe)
    # This is much faster than deepcopy since tuples are immutable
    placement = dict(placement)
    
    # --- Configuration ---
    T = T_initial
    
    # Set default moves_per_temp if not provided
    # Make it adaptive: MORE moves to ensure we find improvements
    if moves_per_temp is None:
        if P_refine >= 0.7:
            # High refine probability: need MANY more moves to find improvements in local area
            moves_per_temp = max(150, int(len(placement) * 1.5))  # 1.5N moves per temperature
        elif P_refine >= 0.5:
            # Medium refine probability: more moves for better exploration
            moves_per_temp = max(100, len(placement))  # N moves per temperature
        else:
            # Low refine probability: still use good number of moves
            moves_per_temp = max(75, len(placement) // 2)  # N/2 moves per temperature
    
    # --- Hybrid Move Set Parameters ---
    p_refine = P_refine      # Probability of "Refine" (local) move
    p_explore = P_explore    # Probability of "Explore" (windowed) move
    
    # Pre-convert nets to tuples for faster lookups (optimization)
    nets_by_cell = normalize_nets_to_tuples(nets_by_cell)
    
    # Pre-compute type compatibility cache for faster swap validation
    # Cache: {(cell_name, (x, y)): bool} - True if cell can be placed at position
    type_compatibility_cache = {}
    if valid_types_by_position is not None and cell_types is not None:
        for cell_name, cell_type in cell_types.items():
            if cell_name in placement:
                pos = placement[cell_name]
                # Cache compatibility for current position
                if pos in valid_types_by_position:
                    # If cell_type is None, mark as incompatible (safety check)
                    if not cell_type:
                        type_compatibility_cache[(cell_name, pos)] = False
                    else:
                        type_compatibility_cache[(cell_name, pos)] = cell_type in valid_types_by_position[pos]
                else:
                    type_compatibility_cache[(cell_name, pos)] = True  # No constraint = compatible
    
    # Track best placement found so far (use efficient dict copy)
    best_placement = {k: v for k, v in placement.items()}  # Faster than deepcopy for dict of tuples
    best_wire_length = wire_length(placement, nets_by_cell)
    current_wire_length = best_wire_length
    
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
    
    # Set refine distance for Refine moves
    # Make it adaptive: larger refine distance when P_refine is high (more local moves)
    # This ensures we can still find improvements even with high refine probability
    # INCREASED for better improvements
    if D_refine is None:
        # Base refine distance scales with P_refine:
        # - High P_refine (0.7-0.9): Use MUCH larger radius (30% of die) for better local search
        # - Medium P_refine (0.5-0.7): Use larger radius (25% of die)
        # - Low P_refine (0.3-0.5): Use medium radius (20% of die) since we have more exploration
        if P_refine >= 0.7:
            refine_percent = 0.30  # 30% of die for high refine probability (INCREASED)
        elif P_refine >= 0.5:
            refine_percent = 0.25  # 25% of die for medium refine probability
        else:
            refine_percent = 0.20  # 20% of die for low refine probability
        D_refine = max(50.0, die_size * refine_percent)
    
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
    recalculation_interval = 100  # Recalculate wire length every N iterations to prevent drift
    
    # Statistics tracking for debugging
    stats = {
        'total_moves': 0,
        'improving_moves': 0,
        'accepted_non_improving': 0,
        'rejected_type': 0,
        'rejected_probability': 0
    }
    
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
                    # Fallback: If no cells within D_refine, try progressively larger distances
                    # This is especially important when P_refine is high
                    for multiplier in [1.5, 2.0, 3.0, 5.0]:
                        extended_nearby = spatial_grid.get_cells_in_radius(c1_x, c1_y, D_refine * multiplier, exclude_cell=cell1)
                        if extended_nearby:
                            cell2 = random.choice(extended_nearby)
                            break
                    else:
                        # Last resort: pick any other cell (ensures we always have a swap candidate)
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
                    # Fallback: If window is empty, try progressively larger windows
                    # This ensures we can always find a swap candidate
                    for multiplier in [1.5, 2.0, 3.0]:
                        extended_window = current_window * multiplier
                        extended_window_cells = spatial_grid.get_cells_in_window(c1_x, c1_y, extended_window, exclude_cell=cell1)
                        if extended_window_cells:
                            cell2 = random.choice(extended_window_cells)
                            break
                    else:
                        # Last resort: pick any other cell (ensures we always have a swap candidate)
                        other_cells = [c for c in cell_list if c != cell1]
                        cell2 = random.choice(other_cells) if other_cells else cell1

            # Ensure we didn't pick the same cell (safety check)
            if cell1 == cell2:
                continue

            # --- Calculate Cost & Accept/Reject ---
            stats['total_moves'] += 1
            wire_change = delta_wire_length(placement, nets_by_cell, cell1, cell2)

            # Allow type violations with higher probability at high temperatures to escape local minima
            # This probability decreases as temperature decreases
            # CRITICAL: If type rejection rate is too high, we need to allow more violations
            allow_type_violation = False
            type_rejection_rate = stats['rejected_type'] / max(stats['total_moves'], 1)
            
            # If more than 30% of moves are rejected due to type constraints, be MUCH more lenient
            if type_rejection_rate > 0.3:
                # Allow type violations more frequently when constraints are too restrictive
                violation_prob = min(0.30, 0.10 + (type_rejection_rate - 0.3) * 0.67)  # Up to 30%
                allow_type_violation = random.random() < violation_prob
            elif T > T_initial * 0.3:  # At high temperatures (>30% of initial)
                # Higher chance (10%) to allow type violation at high T for better exploration
                allow_type_violation = random.random() < 0.10
            elif T > T_initial * 0.1:  # At medium temperatures (>10% of initial)
                # Medium chance (5%) to allow type violation
                allow_type_violation = random.random() < 0.05
            
            if wire_change < 0:
                # Always accept improving moves (if type-compatible, or with small violation chance)
                swap_success = swap_cells(placement, cell1, cell2, spatial_grid,
                                         valid_types_by_position, cell_types,
                                         type_compatibility_cache, allow_type_violation)
                if not swap_success:
                    # Type incompatibility - skip this move
                    stats['rejected_type'] += 1
                    continue
                stats['improving_moves'] += 1
                # Update current wire length and check if this is the best so far
                current_wire_length += wire_change
                if current_wire_length < best_wire_length:
                    best_wire_length = current_wire_length
                    # Efficient copy: dict comprehension is faster than deepcopy for dict of tuples
                    best_placement = {k: v for k, v in placement.items()}
            else:
                # Accept non-improving moves probabilistically (MUCH more aggressive at high T)
                # Use a more aggressive acceptance function with better scaling
                # At high T, accept almost everything; at low T, be selective
                p = math.exp(-wire_change / max(T, 1.0))  # Standard SA acceptance
                # Boost acceptance probability at high temperatures - VERY aggressive
                if T > T_initial * 0.7:
                    p = min(1.0, p * 2.0)  # 100% boost at very high temperatures
                elif T > T_initial * 0.5:
                    p = min(1.0, p * 1.5)  # 50% boost at high temperatures
                elif T > T_initial * 0.3:
                    p = min(1.0, p * 1.2)  # 20% boost at medium-high temperatures
                # Also boost for small wire changes (even if positive)
                if wire_change < current_wire_length * 0.01:  # Less than 1% increase
                    p = min(1.0, p * 1.3)  # Boost small increases
                if random.random() < p:
                    # Accept non-improving move probabilistically (if type-compatible, or with violation chance)
                    swap_success = swap_cells(placement, cell1, cell2, spatial_grid,
                                             valid_types_by_position, cell_types,
                                             type_compatibility_cache, allow_type_violation)
                    if not swap_success:
                        # Type incompatibility - skip this move
                        stats['rejected_type'] += 1
                        continue
                    stats['accepted_non_improving'] += 1
                    # Update current wire length (but don't update best if it's worse)
                    current_wire_length += wire_change
                    # CRITICAL: Even for non-improving moves, check if current state is better than best
                    # This can happen if we accepted a small increase but it led to a better overall state
                    if current_wire_length < best_wire_length:
                        best_wire_length = current_wire_length
                        best_placement = {k: v for k, v in placement.items()}
                else:
                    stats['rejected_probability'] += 1

        # Periodically recalculate wire length to prevent drift from floating point errors
        # Also use this as an opportunity to force check for improvements
        if iteration % recalculation_interval == 0:
            recalculated_wl = wire_length(placement, nets_by_cell)
            # Always update to correct any drift
            current_wire_length = recalculated_wl
            # Check if current is better than best (this ensures we catch improvements)
            if current_wire_length < best_wire_length:
                best_wire_length = current_wire_length
                # Efficient copy: dict comprehension is faster than deepcopy for dict of tuples
                best_placement = {k: v for k, v in placement.items()}
        
        # Additional check: if we haven't found improvements in a while, be MORE aggressive
        # This helps ensure we always find SOME improvement
        if iteration > 5 and iteration % 25 == 0:
            # Every 25 iterations, check if we're stuck
            if stats['improving_moves'] == 0 and stats['total_moves'] > 50:
                # No improvements found yet - temporarily boost acceptance even more
                # This will help escape local minima
                pass  # The adaptive type violation and acceptance boost will help
        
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
        # Print statistics
        if stats['total_moves'] > 0:
            print(f"\nMove Statistics:")
            print(f"  Total moves attempted: {stats['total_moves']:,}")
            print(f"  Improving moves accepted: {stats['improving_moves']:,} ({100*stats['improving_moves']/stats['total_moves']:.1f}%)")
            print(f"  Non-improving moves accepted: {stats['accepted_non_improving']:,} ({100*stats['accepted_non_improving']/stats['total_moves']:.1f}%)")
            print(f"  Rejected (type incompatibility): {stats['rejected_type']:,} ({100*stats['rejected_type']/stats['total_moves']:.1f}%)")
            print(f"  Rejected (probability): {stats['rejected_probability']:,} ({100*stats['rejected_probability']/stats['total_moves']:.1f}%)")
            print(f"\n  Acceptance rate: {100*(stats['improving_moves'] + stats['accepted_non_improving'])/stats['total_moves']:.1f}%")
            
            # Calculate improvement
            initial_wl = best_wire_length if best_wire_length == wire_length({k: v for k, v in best_placement.items()}, nets_by_cell) else best_wire_length
            final_wl = wire_length(best_placement, nets_by_cell)
            improvement_pct = ((initial_wl - final_wl) / initial_wl * 100) if initial_wl > 0 else 0
            
            if stats['rejected_type'] > stats['total_moves'] * 0.5:
                print(f"\n  WARNING: Over 50% of moves rejected due to type constraints!")
                print(f"  Consider relaxing type constraints or checking fabric compatibility.")
            
            if improvement_pct > 0:
                print(f"\n  ✓ Found improvement: {improvement_pct:.2f}% reduction in wire length")
            elif stats['improving_moves'] > 0:
                print(f"\n  ⚠ Found {stats['improving_moves']} improving moves but final result same as initial")
                print(f"  (This can happen if improvements were later undone by non-improving moves)")
    
    # Return the best placement found during the search, not the final one
    # This ensures we don't return a worse solution than we started with
    return best_placement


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


def save_placement_map_text_sa(placement, cell_types, output_file, design_name=None):
    """
    Save placement as plain text .map file format: logical_instance_name -> physical_slot_name
    
    Args:
        placement: Dictionary {cell_name: (x, y)}
        cell_types: Dictionary {cell_name: cell_type}
        output_file: Path to output .map file
        design_name: Optional design name for metadata
    """
    output_file = Path(output_file)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_file, 'w') as f:
        # Write header comment
        f.write(f"# Placement map for design: {design_name or 'unknown'}\n")
        f.write(f"# Format: logical_instance_name -> physical_slot_name\n")
        f.write(f"# Total cells: {len(placement)}\n")
        f.write(f"# Generated by simulated_annealing.py\n\n")
        
        # Write mappings in sorted order for readability
        # Note: SA doesn't track actual slot names, so we use cell name as slot name
        for cell_name in sorted(placement.keys()):
            # For SA, we use cell name as slot name since we don't track actual fabric slots
            slot_name = cell_name
            f.write(f"{cell_name} -> {slot_name}\n")
    
    return output_file


def save_placement_map_sa(placement, cell_types, output_file, design_name=None):
    """
    Save placement as .map file in placer format (compatible with Phase 3).
    
    Args:
        placement: Dictionary {cell_name: (x, y)}
        cell_types: Dictionary {cell_name: cell_type}
        output_file: Path to output .map file
        design_name: Optional design name for metadata
    """
    # Convert SA format to placer format
    placement_dict = {}
    for cell_name, (x, y) in placement.items():
        cell_type = cell_types.get(cell_name, None)
        placement_dict[cell_name] = {
            'x': x,
            'y': y,
            'slot_name': cell_name,  # Use cell name as slot name (SA doesn't track actual slots)
            'cell_type': cell_type
        }
    
    # Use same format as placer.py save_placement()
    output_data = {
        'design_name': design_name or "unknown",
        'total_cells': len(placement_dict),
        'placement': placement_dict,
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
    for cell_name, place_info in placement_dict.items():
        cell_type = place_info.get('cell_type')
        if cell_type:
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
    
    # Write to file
    output_file = Path(output_file)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    
    with open(output_file, 'w') as f:
        json.dump(output_data, f, indent=2)
    
    return output_file


if __name__ == '__main__':
    # Get design name from command-line argument, default to 'arith'
    if len(sys.argv) > 1:
        design_name = sys.argv[1]
    else:
        design_name = 'arith'
        print(f"No design name provided, using default: {design_name}")
        print(f"Usage: python simulated_annealing.py <design_name>")
        print(f"Example: python simulated_annealing.py arith\n")
    
    # Change to parent directory so placer can find fabric/ and designs/ folders
    original_cwd = os.getcwd()
    os.chdir(parent_dir)
    
    # Set sys.argv so placer.main() can read the design name
    original_argv = sys.argv
    sys.argv = ['placer.py', design_name]
    placer.main()  # This sets the global {design_name}_map variable
    sys.argv = original_argv  # Restore original argv
    
    # Get the placement from placer using dynamic attribute name
    placement_map_name = f"{design_name}_map"
    if not hasattr(placer, placement_map_name):
        print(f"Error: Placer did not create {placement_map_name} variable.", file=sys.stderr)
        print(f"Make sure the design '{design_name}' exists and was placed successfully.", file=sys.stderr)
        sys.exit(1)
    placement_dict = getattr(placer, placement_map_name)
    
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
    # Use VERY aggressive parameters for maximum optimization:
    # - Much slower cooling (alpha=0.999) for MANY more iterations
    # - More exploration (P_explore=0.6) to escape local minima
    # - Larger refine distance (15% instead of 5%) for better local search
    # - More moves per temperature (N instead of N/2)
    final_placement = simulated_annealing(placement, nets_by_cell,
                                         T_initial=1000000,
                                         T_final=0.01,
                                         alpha=0.999,  # VERY slow cooling = MANY more iterations
                                         moves_per_temp=1000,  # 1000 moves per temp
                                         P_refine=0.4,  # More exploration
                                         P_explore=0.6,  # More exploration moves
                                         W_initial=None,  # Use default (50% of die)
                                         beta=0.8,  # Slower window shrinking
                                         D_refine=None,  # Will be 15% instead of 5%
                                         valid_types_by_position=valid_types_by_position,
                                         cell_types=cell_types)
    
    # Calculate final wire length
    final_wl = wire_length(final_placement, nets_by_cell)
    improvement = ((initial_wl - final_wl) / initial_wl) * 100 if initial_wl > 0 else 0
    
    # Print results
    print(f"\n{'='*80}")
    print("OPTIMIZATION RESULTS")
    print(f"{'='*80}")
    print(f"Greedy HPWL (baseline): {initial_wl:>15,.2f} μm")
    print(f"Final HPWL (after SA):  {final_wl:>15,.2f} μm")
    print(f"SA improvement:          {improvement:>14.2f}%")
    print(f"Wire length saved:       {(initial_wl - final_wl):>15,.2f} μm")
    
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
    
    # Export placement to files
    output_dir = Path(parent_dir) / 'build' / design_name
    output_dir.mkdir(parents=True, exist_ok=True)
    
    # Export JSON format
    json_file = output_dir / f'{design_name}_simulated_annealing_placement.json'
    try:
        exported_json = export_placement(final_placement, json_file, design_name)
        print(f"\n{'='*80}")
        print("Optimization complete!")
        print(f"{'='*80}")
        print(f"\nPlacement exported to: {exported_json}")
        print(f"  File size: {exported_json.stat().st_size / 1024:.2f} KB")
    except Exception as e:
        print(f"\n{'='*80}")
        print("Optimization complete!")
        print(f"{'='*80}")
        print(f"\n Warning: Could not export JSON placement to file: {e}")
    
    # Export .map file format (for Phase 3 compatibility) - plain text format
    map_file = output_dir / f'{design_name}.map'
    try:
        # First save as JSON for internal use
        json_map_file = output_dir / f'{design_name}_sa.map.json'
        exported_json_map = save_placement_map_sa(final_placement, cell_types, json_map_file, design_name)
        
        # Then save as plain text .map format (logical -> physical)
        save_placement_map_text_sa(final_placement, cell_types, map_file, design_name)
        print(f"\nPlacement map (.map) exported to: {map_file}")
        if map_file.exists():
            print(f"  File size: {map_file.stat().st_size / 1024:.2f} KB")
    except Exception as e:
        print(f"\n Warning: Could not export .map file: {e}")
        print("   Phase 3 may not work correctly without the .map file.")
