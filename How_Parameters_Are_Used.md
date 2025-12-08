# How SA Parameters Are Used in the Code

## Overview
This document explains exactly how each parameter is used in the simulated annealing algorithm.

---

## 1. Cooling Rate — `alpha` (0.85 → 0.995)

### Where it's used:
**Line 739:** `T *= alpha`

### How it works:
```python
# Main loop (line 573)
while T > T_final:
    # ... perform moves_per_temp swaps ...
    
    # Cool temperature: T_new = T_old × alpha
    T *= alpha  # Line 739
```

### Effect:
- **Higher alpha (0.995)**: Temperature decreases slowly → More iterations → Better quality
- **Lower alpha (0.85)**: Temperature decreases quickly → Fewer iterations → Faster runtime

**Example:**
- With `alpha=0.98`: After 100 iterations, T = 100000 × (0.98)^100 ≈ 13,262
- With `alpha=0.85`: After 100 iterations, T = 100000 × (0.85)^100 ≈ 0.0001 (cools much faster)

---

## 2. Moves per Temperature — `moves_per_temp` (0.1N → 2.5N)

### Where it's used:
**Line 585:** `for _ in range(moves_per_temp):`

### How it works:
```python
# For each temperature step (line 573)
while T > T_final:
    # Update window size based on temperature
    current_window = W_initial * (temp_ratio ** beta)
    
    # Perform moves_per_temp swaps at this temperature
    for _ in range(moves_per_temp):  # Line 585
        # Pick cell1
        cell1 = random.choice(cell_list)
        
        # Choose move type based on P_refine/P_explore
        is_refine_move = random.random() < p_refine
        
        if is_refine_move:
            # REFINE: Find nearby cell within D_refine
            ...
        else:
            # EXPLORE: Find cell within current_window
            ...
        
        # Attempt swap and accept/reject based on cost
        ...
```

### Effect:
- **More moves (2.5N)**: More swap attempts per temperature → Better exploration → Longer runtime
- **Fewer moves (0.1N)**: Fewer swap attempts → Faster → May miss improvements

**Example:**
- With `moves_per_temp = 463` (for arith design with 463 cells):
  - At each temperature, algorithm tries 463 swaps
  - Higher value = more chances to find good swaps

---

## 3. Move Mix — `P_refine` / `P_explore`

### Where it's used:
**Line 590:** `is_refine_move = random.random() < p_refine`

### How it works:
```python
# Set probabilities (line 471-472)
p_refine = P_refine      # Probability of "Refine" (local) move
p_explore = P_explore    # Probability of "Explore" (windowed) move

# For each move attempt (line 585)
for _ in range(moves_per_temp):
    cell1 = random.choice(cell_list)
    
    # Decide move type based on probability (line 590)
    is_refine_move = random.random() < p_refine
    
    if is_refine_move:
        # REFINE: Local swap within D_refine distance (line 592-614)
        # Find cell2 within D_refine of cell1
        nearby_cells = spatial_grid.get_cells_in_radius(
            c1_x, c1_y, D_refine, exclude_cell=cell1
        )
        cell2 = random.choice(nearby_cells)
    else:
        # EXPLORE: Windowed swap within current_window (line 616-639)
        # Find cell2 within current_window of cell1
        window_cells = spatial_grid.get_cells_in_window(
            c1_x, c1_y, current_window, exclude_cell=cell1
        )
        cell2 = random.choice(window_cells)
```

### Effect:
- **High P_refine (0.9)**: 90% local swaps → Focus on fine-tuning nearby cells
- **Balanced (0.7/0.3)**: 70% local, 30% global → Good mix
- **High P_explore (0.5/0.5)**: 50% global swaps → More exploration

**Example:**
- With `P_refine=0.7, P_explore=0.3`:
  - 70% of moves are local swaps (within D_refine distance)
  - 30% of moves are windowed swaps (within shrinking window)

---

## 4. Window Cooling — `beta` (0.5 → 2.0)

### Where it's used:
**Line 579:** `current_window = W_initial * (temp_ratio ** beta)`

### How it works:
```python
# Main loop (line 573)
while T > T_final:
    # Calculate temperature ratio
    temp_ratio = T / T_initial  # Line 578
    
    # Update exploration window size (line 576-583)
    # Window shrinks as temperature decreases
    current_window = W_initial * (temp_ratio ** beta)  # Line 579
    
    # Ensure minimum window size
    min_window = W_initial * 0.05
    current_window = max(current_window, min_window)  # Line 583
    
    # Use current_window for EXPLORE moves (line 622)
    for _ in range(moves_per_temp):
        if not is_refine_move:
            # EXPLORE: Use current_window (which shrinks over time)
            window_cells = spatial_grid.get_cells_in_window(
                c1_x, c1_y, current_window, exclude_cell=cell1
            )
```

### Effect:
- **Higher beta (2.0)**: Window shrinks quickly → Faster transition to local search
- **Lower beta (0.5)**: Window shrinks slowly → More exploration time

**Example:**
- With `beta=1.0, W_initial=500μm`:
  - At T = 50,000 (50% of initial): `current_window = 500 × (0.5)^1.0 = 250μm`
  - At T = 10,000 (10% of initial): `current_window = 500 × (0.1)^1.0 = 50μm`
  
- With `beta=2.0` (faster shrinking):
  - At T = 50,000: `current_window = 500 × (0.5)^2.0 = 125μm` (shrinks faster)
  - At T = 10,000: `current_window = 500 × (0.1)^2.0 = 5μm` (much smaller)

---

## Complete Flow Example

### With parameters: `alpha=0.98, moves_per_temp=100, P_refine=0.7, beta=1.0`

```python
T = 100000  # Initial temperature
W_initial = 500  # Initial window size

# Iteration 1
temp_ratio = 100000 / 100000 = 1.0
current_window = 500 × (1.0)^1.0 = 500μm  # Full window
for i in range(100):  # 100 moves
    if random() < 0.7:  # 70% chance
        # REFINE: Find cell within D_refine
    else:  # 30% chance
        # EXPLORE: Find cell within 500μm window
T *= 0.98  # T = 98,000

# Iteration 2
temp_ratio = 98000 / 100000 = 0.98
current_window = 500 × (0.98)^1.0 = 490μm  # Slightly smaller
for i in range(100):  # 100 moves
    # Same process...
T *= 0.98  # T = 96,040

# ... continues until T < 0.01
```

---

## Key Interactions

### 1. `alpha` × `moves_per_temp` = Total Runtime
- More iterations (higher alpha) × More moves per iteration = Much longer runtime
- Example: `alpha=0.995` with `moves_per_temp=2.5N` = Very long runtime

### 2. `P_refine` affects `moves_per_temp` default
- If `P_refine >= 0.7`: Default `moves_per_temp = 1.5N` (more moves needed)
- If `P_refine < 0.5`: Default `moves_per_temp = 0.5N` (fewer moves needed)

### 3. `beta` controls exploration-to-refinement transition
- Low `beta`: Window stays large longer → More exploration
- High `beta`: Window shrinks quickly → Faster transition to refinement

### 4. `P_refine` affects `D_refine` default
- High `P_refine (>=0.7)`: `D_refine = 30% of die` (larger local search radius)
- Low `P_refine (<0.5)`: `D_refine = 20% of die` (smaller local search radius)

---

## Summary

| Parameter | Used At | Effect |
|-----------|---------|--------|
| `alpha` | Line 739: `T *= alpha` | Controls cooling speed → Number of iterations |
| `moves_per_temp` | Line 585: `for _ in range(moves_per_temp)` | Controls swaps per temperature → Exploration depth |
| `P_refine` | Line 590: `random() < p_refine` | Controls local vs. global move ratio |
| `beta` | Line 579: `(temp_ratio ** beta)` | Controls window shrinking speed → Exploration duration |

All parameters work together to balance exploration (finding good regions) and exploitation (refining solutions).

