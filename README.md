# Structured ASIC Place and Route Flow

A complete Place and Route (PnR) flow for Structured ASIC designs, featuring greedy placement, simulated annealing optimization, clock tree synthesis (CTS), and ECO generation.

## Overview

This project implements a multi-phase PnR flow:

1. **Phase 1: Validation & Visualization** - Validate designs against fabric constraints
2. **Phase 2: Placement** - Greedy I/O-driven placement + Simulated Annealing optimization
3. **Phase 3: CTS & ECO** - Clock tree synthesis and Engineering Change Order generation

## Prerequisites

Before you begin, ensure you have the following installed:

-   **Git**: For cloning the repository.
-   **Python 3.7+**: The core language for most scripts.
-   **pip**: Python's package installer (usually comes with Python).
-   **Make**: A build automation tool.
    -   **Windows Users**: `make` is not native to PowerShell/CMD.
        -   **Recommended**: Use [Git Bash](https://git-scm.com/download/win) (comes with Git for Windows) or a [WSL (Windows Subsystem for Linux)](https://docs.microsoft.com/en-us/windows/wsl/install) environment where `make` is available.
        -   Alternatively, you can install `make` via [MSYS2](https://www.msys2.org/).

### Python Dependencies

Install the required Python packages:

```bash
pip install numpy pandas openpyxl matplotlib pyyaml
```

## OpenROAD Installation (Required for Routing and STA)

OpenROAD is a powerful open-source place and route suite. For this project, you will need the OpenROAD tool for routing (`route.tcl`) and static timing analysis (`sta.tcl`).

**Windows Users**: OpenROAD is primarily developed for Linux. The recommended way to run OpenROAD on Windows is via [WSL (Windows Subsystem for Linux)](https://docs.microsoft.com/en-us/windows/wsl/install) or a [Docker container](https://docs.docker.com/desktop/install/windows-install/).

### Recommended: WSL (Windows Subsystem for Linux)

1.  **Install WSL**: Follow Microsoft's guide to install WSL and a Linux distribution (e.g., Ubuntu).
    ```bash
    wsl --install
    ```
2.  **Install Linux Prerequisites**: Inside your WSL environment, install common build tools and dependencies.
    ```bash
    sudo apt update
    sudo apt install -y build-essential autoconf libtool libtcl-dev tk-dev libcairo2-dev libx11-dev
    ```
3.  **Build OpenROAD**: Follow the official OpenROAD build instructions for Linux. Typically, this involves cloning the repository and building from source:
    ```bash
    git clone --recursive https://github.com/The-OpenROAD-Project/OpenROAD.git
    cd OpenROAD
    mkdir build
    cd build
    cmake ..
    make -j$(nproc)
    sudo make install
    ```
4.  **Add to PATH**: Ensure `openroad` executable is in your PATH. You might need to add `export PATH="/usr/local/bin:$PATH"` to your `~/.bashrc` or `~/.zshrc` in WSL.

### Alternative: Docker

1.  **Install Docker Desktop**: Download and install [Docker Desktop for Windows](https://docs.docker.com/desktop/install/windows-install/).
2.  **Pull OpenROAD Image**: You can pull a pre-built OpenROAD Docker image. Consult the OpenROAD documentation for the latest official image.
    ```bash
    docker pull openroad/openroad:latest # (or a specific version)
    ```
3.  **Run OpenROAD via Docker**: You will need to mount your project directory into the Docker container to access your design files.
    ```bash
    docker run -it -v C:/path/to/your/Structured_ASIC-main:/project openroad/openroad:latest /bin/bash
    # Inside the container:
    cd /project
    # Now you can run your tcl scripts with openroad
    DESIGN_NAME=6502 openroad -metrics -no_init -tcl route.tcl
    ```

## Quick Start

```bash
# Run complete flow for all designs
make all

# Run for a specific design
make place DESIGN=6502
make sa DESIGN=6502
make eco DESIGN=6502

# Run SA analysis with experiments
make analyze-sa DESIGN=6502
```

## Directory Structure

```
Structured_ASIC/
├── src/                    # Core source files
│   ├── placer.py          # Greedy I/O-driven placer
│   ├── simulated_annealing.py  # SA optimization
│   ├── eco_generator.py   # CTS and ECO generation
│   ├── validator.py       # Design validation
│   └── visualize.py       # Visualization utilities
├── fabric/                 # Fabric definition files
│   ├── fabric.yaml        # Fabric metadata
│   ├── fabric_cells.yaml  # Cell positions
│   └── pins.yaml          # I/O pin positions
├── designs/               # Design netlists
│   └── *_mapped.json      # Technology-mapped designs
├── build/                 # Output directory (per design)
│   └── <design>/
│       ├── *.map          # Placement mapping
│       ├── *_final.v      # Final Verilog netlist
│       ├── sa_experiments.xlsx  # SA analysis results
│       └── *.png          # Visualization plots
├── export_sa_analysis.py  # SA experiment analysis tool
├── run_sa_experiments.py  # SA experiment runner
├── plot_sa_experiments.py # SA results plotter
└── Makefile               # Build automation
```

## SA Analysis & Export (Task 1.D)

### Running SA Experiments

Run comprehensive SA parameter exploration with Excel export:

```bash
# Run SA analysis for a design (15 experiments by default)
make analyze-sa DESIGN=6502

# Run for all designs
make analyze-sa-all

# Export existing results only (no new experiments)
make export-sa DESIGN=6502
```

### Direct Script Usage

```bash
# Run with custom options
python export_sa_analysis.py <design_name> [options]

# Options:
#   --num-experiments N      Number of experiments (default: 15)
#   --min-sa-improvement P   Minimum improvement threshold % (default: 5)
#   --export-only            Only export existing results
#   --aggressive-retry       Retry with aggressive params if improvement is low

# Examples:
python export_sa_analysis.py 6502 --num-experiments 20 --min-sa-improvement 10
python export_sa_analysis.py arith --export-only
```

### Output Files

All SA analysis outputs are saved to `build/<design_name>/`:

| File | Description |
|------|-------------|
| `sa_experiments.xlsx` | Excel workbook with raw data and summary statistics |
| `sa_cooling_rate_vs_hpwl.png` | Impact of cooling rate (α) on HPWL |
| `sa_moves_per_temp_vs_hpwl.png` | Impact of moves per temperature on HPWL |
| `sa_initial_temp_vs_hpwl.png` | Impact of initial temperature on HPWL |
| `sa_refine_prob_vs_hpwl.png` | Impact of refine probability on HPWL |
| `sa_window_vs_hpwl.png` | Impact of exploration window on HPWL |
| `sa_knob_analysis.png` | Runtime vs HPWL scatter with Pareto frontier |
| `<design>_sa_experiments.json` | Raw experiment data (JSON) |
| `<design>_sa_experiments.csv` | Raw experiment data (CSV) |

### Excel Format

#### Sheet 1: Raw Experiments Data

| Column | Description |
|--------|-------------|
| Experiment_ID | Unique experiment identifier |
| T_initial | Initial temperature |
| Cooling_Rate_Alpha | Cooling rate (α) |
| Moves_Per_Temp_N | Moves per temperature step |
| Refine_Prob | Probability of refine (local) move |
| Explore_Prob | Probability of explore (windowed) move |
| W_initial | Initial exploration window size (μm) |
| Window_Cooling_Beta | Window cooling rate (β) |
| Greedy_HPWL_um | HPWL after greedy placement, before SA (μm) |
| Final_HPWL_um | HPWL after SA optimization (μm) |
| Improvement_Percent | `(Greedy - Final) / Greedy * 100` |
| Runtime_seconds | SA execution time |
| Notes | Tags: `LOW_IMPROVEMENT`, `HIGH_IMPROVEMENT`, `AGGRESSIVE_RETRY` |

#### Sheet 2: Summary Statistics

- **Metric Statistics**: Min, Max, Mean, Median, Std_Dev for each metric
- **Best Configurations**: Best HPWL, Fastest Runtime, Highest Improvement
- **Improvement Summary**: Average and maximum SA improvement percentages

### SA Improvement Metrics

The SA improvement is calculated as:

```
Improvement_Percent = (Greedy_HPWL - Final_HPWL) / Greedy_HPWL × 100
```

- **Greedy_HPWL**: Wire length immediately after greedy placement (baseline)
- **Final_HPWL**: Wire length after SA optimization
- **Minimum Threshold**: Configurable via `--min-sa-improvement` (default: 5%)

Experiments with improvement below the threshold are tagged as `LOW_IMPROVEMENT` in the Notes column. The console output includes:

```
Average SA improvement: X.XX% over greedy
Best improvement: Y.YY% (Experiment_ID=Z)
```

### SA Parameters Explored

| Parameter | Range | Description |
|-----------|-------|-------------|
| Cooling Rate (α) | 0.85 - 0.995 | Temperature decay rate per iteration |
| Moves per Temp (N) | N/5 - 2N | Number of swap attempts per temperature |
| Refine Probability | 0.5 - 0.9 | Probability of local (refine) moves |
| Window Cooling (β) | 0.5 - 2.0 | Exploration window decay exponent |
| Initial Temperature | 10K - 1M | Starting temperature |

## Makefile Targets

### Main Targets

| Target | Description |
|--------|-------------|
| `make all` | Run complete flow (Phase 1+2+3+4+5) for all designs |
| `make phase1_all` | Validate all designs + generate fabric layout |
| `make phase2_all` | Place all designs (greedy + SA) + visualizations |
| `make phase3_all` | Generate CTS & ECO for all designs |
| `make phase4_all` | Rename Verilog instances & generate SDC for all designs |
| `make phase_4_5_all` | Generate DEF, route, and perform STA for all designs |

### Single Design Targets

| Target | Description |
|--------|-------------|
| `make validate DESIGN=<name>` | Validate a design on the fabric |
| `make place DESIGN=<name>` | Place a design (greedy placer) |
| `make sa DESIGN=<name>` | Optimize placement with SA |
| `make eco DESIGN=<name>` | Generate CTS and ECO netlist |
| `make rename DESIGN=<name>` | Rename Verilog instances to physical slot names |
| `make sdc DESIGN=<name>` | Generate SDC (Synopsys Design Constraints) file |
| `make make_def DESIGN=<name>` | Generate DEF (Design Exchange Format) file |
| `make route DESIGN=<name>` | Route the design using OpenROAD |
| `make sta DESIGN=<name>` | Perform Static Timing Analysis using OpenROAD |
| `make visualize` | Generate fabric layout plot |
| `make visualize_placement DESIGN=<name>` | Generate density heatmap & histogram |

### SA Analysis Targets

| Target | Description |
|--------|-------------|
| `make analyze-sa DESIGN=<name>` | Run SA experiments & export Excel + graphs |
| `make analyze-sa-all` | Run SA analysis for all designs |
| `make export-sa DESIGN=<name>` | Export existing SA results to Excel |

### Utility

| Target | Description |
|--------|-------------|
| `make clean` | Remove all generated files |
| `make help` | Show help message |

## Available Designs

- `6502` - MOS 6502 processor
- `aes_128` - AES-128 encryption core
- `arith` - Arithmetic unit
- `z80` - Zilog Z80 processor

## Dependencies

### Required

- Python 3.7+
- NumPy
- PyYAML

### Optional (for SA Analysis)

- pandas (`pip install pandas`)
- openpyxl (`pip install openpyxl`) - for Excel export
- matplotlib (`pip install matplotlib`) - for graph generation

Install all dependencies:

```bash
pip install numpy pandas openpyxl matplotlib pyyaml
```

## Workflow

### Standard Flow

```bash
# 1. Validate design
make validate DESIGN=6502

# 2. Run greedy placement
make place DESIGN=6502

# 3. Optimize with SA
make sa DESIGN=6502

# 4. Generate ECO
make eco DESIGN=6502
```

### With SA Analysis

```bash
# 1. Validate and place
make validate DESIGN=6502
make place DESIGN=6502

# 2. Run SA experiments and generate analysis
make analyze-sa DESIGN=6502

# 3. Review results in:
#    - build/6502/sa_experiments.xlsx
#    - build/6502/sa_*_vs_hpwl.png

# 4. Generate ECO with optimized placement
make eco DESIGN=6502
```

## Machine Specifications

To ensure reproducibility and provide context for performance numbers, please record your machine's specifications here. If using a laptop, ensure it is connected to power during performance-critical runs.

-   **Operating System**: (e.g., Windows 10, Ubuntu 22.04 LTS)
-   **CPU**: (e.g., Intel Core i7-12700H, AMD Ryzen 7 5800X)
-   **CPU Cores/Threads**: (e.g., 14 Cores / 20 Threads)
-   **Memory (RAM)**: (e.g., 32 GB DDR4)
-   **Storage**: (e.g., NVMe SSD)
-   **GPU (if applicable)**: (e.g., NVIDIA GeForce RTX 3060)
-   **Python Version**: (e.g., Python 3.9.7)
-   **OpenROAD Version**: (e.g., OpenROAD v2.0-27048-g12f5d705e1)

## Output Examples

### Console Output (SA Analysis)

```
================================================================================
SA IMPROVEMENT SUMMARY
================================================================================

Average SA improvement: 8.45% over greedy
Best improvement: 15.23% (Experiment_ID=7)

Configuration for best improvement:
  Cooling Rate (α): 0.995
  Moves per Temp (N): 200
  Refine Prob: 70.0%
  Window Cooling (β): 1.00
```

### Generated Graphs

The SA analysis generates 6 PNG graphs:

1. **Cooling Rate vs HPWL** - Shows how slower cooling improves quality
2. **Moves per Temp vs HPWL** - Shows trade-off between runtime and quality
3. **Initial Temp vs HPWL** - Shows impact of starting temperature
4. **Refine Prob vs HPWL** - Shows local vs global search balance
5. **Window Size vs HPWL** - Shows exploration scope impact
6. **Runtime vs HPWL** - Pareto frontier identifying optimal configurations

## Screenshots

Include screenshots of your generated plots and layouts here to visually demonstrate your flow's results. Place your image files in the `build/<design_name>/` directory or a dedicated `images/` directory within your project.

### Fabric Layout

Add the `fabric_layout.png` generated by `make visualize`.

```markdown
![Fabric Layout](build/fabric_layout.png)
```

### Placement Density Heatmap

Add the placement density heatmap (`<design_name>_density.png`) generated by `make visualize_placement DESIGN=<design_name>`.

```markdown
![Placement Density Heatmap (6502)](build/6502/6502_density.png)
```

### Net Length Histogram

Add the net length histogram (`<design_name>_net_length.png`) generated by `make visualize_placement DESIGN=<design_name>`.

```markdown
![Net Length Histogram (6502)](build/6502/6502_net_length.png)
```

### CTS Tree Visualization

Add the clock tree visualization (`<design_name>_cts_tree.png`) generated by `make eco DESIGN=<design_name>`.

```markdown
![CTS Tree Visualization (6502)](build/6502/6502_cts_tree.png)
```

### SA Knob Analysis (Runtime vs. HPWL Pareto Plot)

Add the `_sa_pareto_plot.png` generated by `make analyze-sa DESIGN=<design_name>`.

```markdown
![SA Knob Analysis (6502)](build/6502/6502_sa_pareto_plot.png)
```

### Final Layout Screenshot (Post-Routing)

After running routing and STA, take a screenshot of your final routed design using OpenROAD's GUI (`openroad -gui` or `klayout`).

```markdown
![Final Routed Layout (6502)](build/6502/6502_routed_layout.png)
```

### Congestion Heatmap (Post-Routing)

If your routing step generates a congestion report, you can visualize it and include a screenshot here.

```markdown
![Congestion Heatmap (6502)](build/6502/6502_congestion.png)
```

### Slack Histogram (Post-STA)

Add the slack histogram (`<design_name>_slack_histogram.png`) from your STA visualization script.

```markdown
![Slack Histogram (6502)](build/6502/6502_slack_histogram.png)
```

### Critical Path Overlay (Post-STA)

Add the critical path overlay (`<design_name>_critical_path.png`) from your STA visualization script.

```markdown
![Critical Path Overlay (6502)](build/6502/6502_critical_path.png)
```

## License

This project is part of the Structured ASIC coursework.
