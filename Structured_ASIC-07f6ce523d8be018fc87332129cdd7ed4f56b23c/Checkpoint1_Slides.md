# Checkpoint 1 Presentation Slides
## Phase 1 & Phase 2: Database, Validation, Visualization & Placement

---

## Slide 1: Validator.py - Overview

### Purpose
- **Validates** if a design fits on the structured ASIC fabric
- Checks **cell type availability** vs design requirements
- Generates **utilization reports** for fabric resources

### Key Functions
1. **`count_fabric_cells()`** - Counts available cells by type from `fabric_cells.yaml`
2. **`count_design_cells()`** - Counts required cells from design netlist
3. **`validate_design_on_fabric()`** - Compares availability vs requirements
4. **`print_utilization_report()`** - Generates formatted utilization table

### Output
- ✅ **PASS**: Design fits (all cell types have sufficient slots)
- ❌ **FAIL**: Design doesn't fit (shows shortages by cell type)
- **Utilization Report**: Logic cells, infrastructure cells, overall usage %

---

## Slide 2: Validator.py - Implementation Details

### Cell Type Mapping
- Maps template names (`R0_NAND_0`) → actual cell types (`sky130_fd_sc_hd__nand2_2`)
- Uses `tile_definition` from `fabric.yaml` for accurate mapping
- Fallback inference from template name patterns

### Validation Checks
```
For each cell type in design:
  if required_count > available_count:
    FAIL - Report shortage
```

### Utilization Categories
- **Logic Cells**: NAND, OR, AND, INV, BUF, DFF (actual computation)
- **Infrastructure**: TAP, DECAP, CONB, FILL (power, ground, tie-offs)

### Example Output
```
Logic cells:        1,234 / 10,000 (12.3%)
Infrastructure:       456 /  5,000 ( 9.1%)
TOTAL:              1,690 / 15,000 (11.3%)
```

---

## Slide 3: visualize.py - Overview

### Purpose
- Creates **professional fabric layout visualization** (`fabric_layout.png`)
- Shows **all fabric cells** color-coded by type
- Displays **I/O pins** around die edges
- Includes **legend, scale bars, and dimensions**

### Key Features
- **Color-coded cells**: Each cell type has distinct color (NAND=red, OR=turquoise, etc.)
- **I/O pin visualization**: Inputs (blue), Outputs (red), Inout (green)
- **Die boundaries**: Core area and die outline
- **Cell count legend**: Top 10 cell types with counts

### Output File
- `build/fabric_layout.png` - High-resolution PNG (~8000px wide)
- Includes title, dimensions, cell counts, pin counts

---

## Slide 4: visualize.py - Implementation Details

### Data Loading
1. Loads `fabric.yaml`, `fabric_cells.yaml`, `pins.yaml`
2. Extracts cell positions (x, y) in micrometers
3. Calculates cell dimensions from site dimensions

### Visualization Pipeline
```
1. Calculate die size (tiles_x × tiles_y × tile_dimensions)
2. Set scale factor (~8000px target width)
3. Draw die boundary (black rectangle)
4. Draw core area (blue rectangle, inset)
5. Draw all cells (color-coded rectangles, 50% transparency)
6. Draw I/O pins (colored circles at edges)
7. Add legend (cell types + counts)
8. Add scale bar and dimensions
```

### Color Palette
- **Logic gates**: Warm colors (red, orange, yellow)
- **Buffers**: Cool colors (green, blue)
- **Infrastructure**: Grayscale (gray, silver, white)

### Cell Type Detection
- Uses template name patterns (`NAND`, `OR`, `BUF`, etc.)
- Maps to full cell type names for color lookup

---

## Slide 5: Simulated Annealing - Algorithm Overview

### Two-Stage Placement Flow
1. **Greedy Placer** (`placer.py`) - Initial placement
   - Seed: Place I/O-connected cells near pins
   - Grow: Place remaining cells at barycenter of neighbors
   
2. **Simulated Annealing** (`simulated_annealing.py`) - Optimization
   - Refines placement to minimize HPWL (Half-Perimeter Wire Length)
   - Uses probabilistic acceptance of worse moves

### SA Objective
- **Minimize**: Total HPWL across all nets
- **Constraint**: Cell types must match slot types (structured ASIC)

### Move Types
- **Refine**: Local swaps (cells within `D_refine` distance)
- **Explore**: Windowed swaps (cells within shrinking window)

---

## Slide 6: Simulated Annealing - Key Knobs (Parameters)

### Temperature Schedule
- **`T_initial`**: Starting temperature (default: 100,000)
- **`T_final`**: Stopping temperature (default: 0.01)
- **`alpha`**: Cooling rate per iteration (default: 0.98)
  - Higher α = slower cooling = better quality, longer runtime
  - Lower α = faster cooling = faster runtime, may miss optima

### Moves per Temperature
- **`moves_per_temp`**: Number of swaps attempted per temperature (default: N/5)
  - More moves = better exploration = longer runtime
  - Fewer moves = faster = may miss improvements

### Hybrid Move Set
- **`P_refine`**: Probability of local refine move (default: 0.7)
- **`P_explore`**: Probability of windowed explore move (default: 0.3)
- **`D_refine`**: Maximum distance for refine moves (default: 5% of die size)
- **`W_initial`**: Initial window size for explore moves (default: 50% of die size)
- **`beta`**: Window cooling rate (default: 1.0)
  - Window shrinks as: `W = W_initial × (T/T_initial)^beta`

---

## Slide 7: Simulated Annealing - Knob Effects

### `alpha` (Cooling Rate)
- **0.85-0.90**: Fast cooling, quick runtime, moderate quality
- **0.95-0.98**: Balanced (default), good quality/runtime trade-off
- **0.99**: Very slow cooling, best quality, longest runtime

### `moves_per_temp`
- **Low (N/10)**: Fast, may miss local optima
- **Medium (N/5)**: Balanced (default)
- **High (N/2)**: Thorough exploration, slower

### `P_refine` vs `P_explore`
- **High refine (0.8-0.9)**: Focus on local optimization
- **Balanced (0.7/0.3)**: Default, good mix
- **High explore (0.5/0.5)**: More global exploration

### `beta` (Window Cooling)
- **Low (0.5)**: Window shrinks slowly, more exploration
- **Medium (1.0)**: Default, balanced
- **High (1.5-2.0)**: Window shrinks quickly, more refinement

---

## Slide 8: SA Experiments - Methodology

### Experiment Design (`run_sa_experiments.py`)
- Runs **5-10+ experiments** with varying knob settings
- Tracks **runtime** and **final HPWL** for each experiment
- Generates **CSV/JSON** output for analysis

### Parameter Variations
1. **Vary `alpha`**: 0.85, 0.90, 0.95, 0.98, 0.99
2. **Vary `moves_per_temp`**: 0.1×N, 0.2×N, 0.3×N, 0.5×N
3. **Vary `P_refine/P_explore`**: (0.5, 0.5), (0.7, 0.3), (0.8, 0.2), (0.9, 0.1)
4. **Vary `beta`**: 0.5, 1.0, 1.5, 2.0

### Metrics Collected
- **Runtime** (seconds)
- **Initial HPWL** (from greedy placer)
- **Final HPWL** (after SA)
- **Improvement %** = (Initial - Final) / Initial × 100

---

## Slide 9: SA Experiments - Analysis & Visualization

### Pareto Frontier Analysis (`plot_sa_experiments.py`)
- **2D Scatter Plot**: Runtime (X) vs Final HPWL (Y)
- **Pareto Frontier**: Non-dominated solutions (red line)
  - Points where no other point has both lower runtime AND lower HPWL
- **Highlights**:
  - Best HPWL (green diamond)
  - Fastest runtime (orange square)
  - Pareto-optimal points (red stars)

### Parameter Analysis Plots
- **alpha vs HPWL**: Effect of cooling rate on quality
- **moves_per_temp vs Runtime**: Effect of moves on speed
- **P_refine vs HPWL**: Effect of refine/explore ratio
- **alpha vs Runtime**: Cooling rate vs speed trade-off

### Key Insights
- **Trade-off**: Lower HPWL typically requires longer runtime
- **Pareto frontier**: Shows optimal knob settings for different goals
- **Recommendations**: Best settings for quality vs speed

---

## Slide 10: SA Knob Analysis - Results & Recommendations

### Typical Findings

#### Best Quality (Lowest HPWL)
- **Settings**: `alpha=0.99`, `moves_per_temp=N/2`, `P_refine=0.8`
- **Runtime**: Longest (~2-5× baseline)
- **Use case**: Final placement, timing-critical designs

#### Fastest Runtime
- **Settings**: `alpha=0.85`, `moves_per_temp=N/10`, `P_refine=0.7`
- **HPWL**: Moderate (may be 5-10% worse than best)
- **Use case**: Quick iterations, early design exploration

#### Balanced (Default Recommendation)
- **Settings**: `alpha=0.98`, `moves_per_temp=N/5`, `P_refine=0.7`, `beta=1.0`
- **Trade-off**: Good quality improvement (10-20%) with reasonable runtime (1-2× baseline)
- **Use case**: General-purpose placement

### Output Files
- `build/[design]/[design]_sa_experiments.csv` - Raw data
- `build/[design]/[design]_sa_pareto_plot.png` - Main visualization
- `build/[design]/[design]_sa_parameter_analysis.png` - Parameter effects

---

## Slide 11: Summary - Phase 1 & Phase 2 Deliverables

### Phase 1: Database, Validation & Visualization
✅ **validator.py**: Validates design fits on fabric
✅ **visualize.py**: Generates `fabric_layout.png`
✅ **Utilization reports**: Cell type usage analysis

### Phase 2: Placement & Analysis
✅ **placer.py**: Greedy Seed & Grow algorithm
✅ **simulated_annealing.py**: SA optimization with type constraints
✅ **run_sa_experiments.py**: Knob exploration framework
✅ **plot_sa_experiments.py**: Visualization and Pareto analysis

### Key Visualizations
1. **`fabric_layout.png`**: Fabric structure overview
2. **`[design]_sa_pareto_plot.png`**: Runtime vs HPWL trade-off
3. **`[design]_sa_parameter_analysis.png`**: Knob effects
4. **`[design]_density.png`**: Placement density heatmap (from visualize.py)
5. **`[design]_net_length.png`**: Net length histogram (from visualize.py)

### Next Steps (Phase 3)
- Clock Tree Synthesis (CTS)
- ECO Netlist Generation
- Power-down tie-off insertion

---

## Appendix: Code Structure

### File Organization
```
src/
├── validator.py          # Phase 1: Design validation
├── visualize.py          # Phase 1: Fabric visualization
├── placer.py            # Phase 2: Greedy placement
└── simulated_annealing.py # Phase 2: SA optimization

run_sa_experiments.py    # Phase 2: Experiment runner
plot_sa_experiments.py   # Phase 2: Results plotting
```

### Key Data Structures
- **`placement`**: `{cell_name: (x, y)}` or `{cell_name: {'x': x, 'y': y, ...}}`
- **`nets_by_cell`**: `{cell_name: [list of nets]}`
- **`slots_by_type`**: `{cell_type: [list of slot dicts]}`
- **`valid_types_by_position`**: `{(x, y): set of valid cell types}`

### Performance Optimizations
- **Spatial Grid**: O(1) cell lookup for nearby swaps
- **Vectorized operations**: NumPy for distance calculations
- **Pre-computed nets**: Tuples for faster lookups
- **Delta HPWL**: Only recalculate affected nets


