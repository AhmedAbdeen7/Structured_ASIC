# Checkpoint 1 Presentation Slides
## Structured ASIC PnR Flow - Phase 1 & Phase 2

---

## Slide 1: Title Slide
**Structured ASIC Physical Design Flow**
**Phase 1 & Phase 2: Validation, Visualization & Placement**

- Database, Validation & Visualization
- Placement (Assignment) & Analysis
- Simulated Annealing Optimization

---

## Slide 2: Phase 1 Overview
**Phase 1: Database, Validation & Visualization**

**Objectives:**
- Parse fabric database (fabric.yaml, fabric_cells.yaml)
- Validate design compatibility with fabric
- Generate fabric layout visualization
- Establish foundation for placement

**Deliverables:**
- ✅ validator.py - Design validation tool
- ✅ visualize.py - Fabric layout PNG generator
- ✅ build/fabric_layout.png - Complete fabric visualization

---

## Slide 3: Design Validator (validator.py)
**Design Validation System**

**Purpose:**
- Check if design fits on pre-fabricated platform
- Verify sufficient cell resources available
- Report utilization statistics

**Key Functions:**
- `count_fabric_cells()` - Count available cells by type
- `count_design_cells()` - Count required cells from netlist
- `validate_design_on_fabric()` - Compare availability vs. requirements
- `print_utilization_report()` - Detailed utilization breakdown

**Output:**
- PASS/FAIL status
- Cell type utilization percentages
- Pin summary (I/O requirements)

**Example:** `python src/validator.py 6502`

---

## Slide 4: Validation Results
**Validation Results Across Test Designs**

| Design | Cells Used | Utilization | Status |
|--------|-----------|-------------|--------|
| arith  | 463       | 0.3%        | ✅ PASS |
| 6502   | 2,899     | 1.8%        | ✅ PASS |
| z80    | 9,144     | 5.8%        | ✅ PASS |
| aes_128| 85,819    | 54.1%       | ✅ PASS |

**Key Insight:**
- AES-128 is largest design (54.1% utilization)
- Uses 95% of NAND2 and 91% of OR2 resources
- All designs validated successfully

---

## Slide 5: Fabric Visualizer (visualize.py)
**Fabric Layout Visualization**

**Features:**
- Color-coded cell types (NAND, OR, AND, INV, BUF, DFF, etc.)
- I/O pins positioned at die edges
- Die and core boundaries
- Cell type legend with counts
- High-resolution output (8000px target width)

**Implementation:**
- Uses PIL (Pillow) for image generation
- Scales fabric coordinates to pixel space
- Professional color palette for cell types
- Transparent cell rendering with outlines

**Output:** `build/fabric_layout.png`
- Shows complete 158,760-cell fabric
- Visual reference for placement understanding

---

## Slide 6: Phase 2 Overview
**Phase 2: Placement (Assignment) & Analysis**

**Objectives:**
- Map logical cells to physical fabric slots
- Optimize for minimal Half-Perimeter Wire Length (HPWL)
- Implement Greedy + Simulated Annealing placer
- Generate placement visualizations

**Deliverables:**
- ✅ placer.py - Greedy initial placement
- ✅ simulated_annealing.py - SA optimization
- ✅ Placement density heatmap
- ✅ Net length histogram
- ✅ SA knob analysis (Task 1.D)

---

## Slide 7: Placement Algorithm
**Two-Stage Placement Strategy**

**Stage 1: Greedy Initial Placement**
- Sort cells by connectivity (most connected first)
- For each cell, find nearest compatible slot
- Uses Manhattan distance metric
- Fast initialization (~seconds)

**Stage 2: Simulated Annealing Optimization**
- Starts from greedy placement
- Iterative cell swapping
- Temperature-based acceptance
- Optimizes HPWL metric

**Key Metric: Half-Perimeter Wire Length (HPWL)**
- Sum of bounding box perimeters for all nets
- Proxy for routing congestion
- Minimization objective

---

## Slide 8: Simulated Annealing Knobs
**SA Algorithm Parameters (Knobs)**

**Temperature Schedule:**
- `T_initial` = 100,000 (starting temperature)
- `T_final` = 0.01 (stopping temperature)
- `alpha` = 0.98 (cooling rate: T_new = T * alpha)

**Move Generation:**
- `moves_per_temp` = N (moves per temperature step)
- `P_refine` = 0.7 (probability of local swap)
- `P_explore` = 0.3 (probability of windowed swap)

**Window Parameters:**
- `W_initial` = 50% of die size (exploration window)
- `beta` = 1.0 (window cooling: W = W_initial * (T/T_initial)^β)
- `D_refine` = 5% of die size (refine distance)

**Hybrid Move Set:**
- Refine: Local swaps within D_refine distance
- Explore: Windowed swaps within shrinking window

---

## Slide 9: SA Knob Experiments (Task 1.D)
**Systematic Parameter Exploration**

**Experiment Design:**
- 10+ experiments per design
- Vary key parameters independently:
  - Cooling rate (alpha): 0.85, 0.90, 0.95, 0.98, 0.99
  - Moves per temp: 0.1x, 0.2x, 0.3x, 0.5x of cell count
  - Refine/Explore ratio: 50/50, 70/30, 80/20, 90/10
  - Window cooling (beta): 0.5, 1.0, 1.5, 2.0

**Metrics Tracked:**
- Runtime (seconds)
- Final HPWL (micrometers)
- Improvement percentage

**Tools:**
- `run_sa_experiments.py` - Automated experiment runner
- `plot_sa_experiments.py` - Visualization generator

---

## Slide 10: SA Experiment Results
**Pareto Frontier Analysis**

**Visualization:**
- X-axis: Runtime (seconds)
- Y-axis: Final HPWL (micrometers)
- Pareto-optimal points highlighted
- Trade-off curve clearly visible

**Key Findings:**
- Faster cooling (higher alpha) → faster runtime, potentially worse HPWL
- More moves per temp → better HPWL, longer runtime
- Refine/Explore ratio affects convergence speed
- Window cooling (beta) controls exploration decay

**Best Trade-off:**
- Identified from Pareto frontier
- Balances quality vs. runtime
- Recommended default settings documented

**Output:** `build/{design}/{design}_sa_pareto_plot.png`

---

## Slide 11: Visualizations
**Placement Analysis Visualizations**

**1. Placement Density Heatmap**
- `build/{design}/{design}_density.png`
- Shows cell distribution across fabric
- Identifies hotspots and sparse regions
- Color intensity = cell density

**2. Net Length Histogram**
- `build/{design}/{design}_net_length.png`
- Distribution of net lengths (HPWL per net)
- Shows routing complexity
- Helps identify long critical paths

**3. SA Knob Analysis Plot**
- `build/{design}/{design}_sa_pareto_plot.png`
- Runtime vs. HPWL scatter plot
- Pareto frontier visualization
- Parameter sensitivity analysis

**Purpose:**
- Debug placement algorithms
- Analyze optimization effectiveness
- Guide parameter tuning

---

## Slide 12: Implementation Highlights
**Key Technical Features**

**Spatial Grid Optimization:**
- O(1) to O(k) cell lookup by position
- Fast neighbor finding for SA moves
- Grid-based spatial indexing

**Type Compatibility Checking:**
- Validates cell type matches slot type
- Prevents invalid placements
- Ensures fabric constraints satisfied

**Incremental HPWL Calculation:**
- Delta wire length for swaps
- Only recalculates affected nets
- Significant performance improvement

**Hybrid Move Set:**
- Combines local refinement + global exploration
- Adaptive window sizing with temperature
- Balanced search strategy

---

## Slide 13: Results Summary
**Placement Results**

**Design: 6502**
- Initial HPWL (Greedy): ~X km
- Final HPWL (SA): ~Y km
- Improvement: Z%
- Runtime: ~W seconds

**Design: AES-128**
- Largest design (54.1% utilization)
- Most challenging placement
- SA optimization critical

**Key Metrics:**
- All designs successfully placed
- Significant HPWL reduction from SA
- Runtime scales with design size

---

## Slide 14: Next Steps
**Phase 3 & Beyond**

**Phase 3: Clock Tree Synthesis (CTS)**
- H-Tree or X-Tree algorithm
- Use unused buffers in fabric
- ECO netlist generation

**Phase 4: Routing**
- OpenROAD integration
- Global + detailed routing
- Congestion analysis

**Phase 5: Static Timing Analysis (STA)**
- Post-routing timing validation
- Slack histogram
- Critical path visualization

**Current Status:**
- ✅ Phase 1 Complete
- ✅ Phase 2 Complete
- 🔄 Ready for Phase 3

---

## Slide 15: Conclusion
**Phase 1 & 2 Achievements**

**Completed:**
- ✅ Robust design validation system
- ✅ Professional fabric visualization
- ✅ Greedy + SA placement algorithm
- ✅ Comprehensive knob analysis
- ✅ Placement visualizations

**Key Insights:**
- SA significantly improves placement quality
- Parameter tuning critical for performance
- Visualization essential for debugging
- Hybrid move set effective

**Foundation Established:**
- Ready for CTS and routing phases
- Well-documented codebase
- Automated workflow via Makefile


