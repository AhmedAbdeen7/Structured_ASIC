# Phase 1: Structured ASIC Validator

Validation and visualization tool for checking if digital designs fit on a structured ASIC fabric.

---

## Quick Start

```bash
# Validate a single design
python src/validator.py 6502

# Generate fabric visualization
python src/visualize.py

# Or use Makefile
make validate DESIGN=6502
make all_designs
```

---

## Project Structure

```
DD2 Project/
├── src/                    # Source code
│   ├── validator.py        # Design validation
│   ├── visualize.py        # Fabric visualization
│   ├── parse_design.py     # Design netlist parser
│   └── fabric_parser.py    # Fabric database builder
│
├── build/                  # Generated outputs
│   └── fabric_layout.png   # Fabric visualization
│
├── fabric/                 # Platform files (input)
│   ├── fabric.yaml         # Technology metadata
│   ├── fabric_cells.yaml   # 158,760 physical cells
│   ├── pins.yaml           # 122 I/O pins
│   └── fabric.lib          # Timing library
│
├── designs/                # Design netlists (input)
│   ├── 6502_mapped.json
│   ├── aes_128_mapped.json
│   ├── arith_mapped.json
│   └── z80_mapped.json
│
├── Makefile               # Build automation
└── README.md              # This file
```

---

## Commands

### Using Python Directly

```bash
# Validate designs
python src/validator.py 6502
python src/validator.py aes_128
python src/validator.py arith
python src/validator.py z80

# Generate fabric visualization
python src/visualize.py
```

### Using Makefile

```bash
# Validate one design
make validate DESIGN=6502

# Validate all designs + generate visualization
make all_designs

# Generate visualization only
make visualize

# Clean outputs
make clean

# Show help
make help
```

---

## Validation Results

All designs successfully validated:

| Design      | Cells   | Utilization | Status |
|-------------|---------|-------------|--------|
| **arith**   | 463     | 0.3%        | ✅ PASS |
| **6502**    | 2,899   | 1.8%        | ✅ PASS |
| **z80**     | 9,144   | 5.8%        | ✅ PASS |
| **aes_128** | 85,819  | 54.1%       | ✅ PASS |

**Note:** AES-128 operates at high utilization (95.2% NAND2, 91.2% OR2)

---

## Outputs

### Validator Output (Console)
- Cell utilization by type
- Logic vs infrastructure breakdown
- Pass/fail status with detailed errors

### Visualization Output (PNG)
- `build/fabric_layout.png` - 8000px wide visualization showing:
  - All 158,760 cells (color-coded by type)
  - 122 I/O pins (color-coded by direction)
  - Die and core boundaries
  - Legend with cell counts
  - Scale bar and dimensions

---

## Fabric Specifications

**Technology:** SkyWater 130nm PDK (`sky130_fd_sc_hd`)

**Die:** 993.6 × 979.2 μm

**Tiles:** 36 × 90 grid

**Total Cells:** 158,760
- NAND2: 48,600 (30.6%)
- OR2: 25,920 (16.3%)
- Inverters: 12,960 (8.2%)
- Buffers: 9,720 (6.1%)
- Flip-flops: 6,480 (4.1%)
- Infrastructure: 55,080 (34.7%)

**I/O Pins:** 122 (30-32 per side)

---

## Dependencies

```bash
pip install pyyaml pillow
```

**Required:**
- Python 3.8+
- PyYAML (for YAML parsing)
- Pillow (for PNG generation)

---

## Development

### Adding New Designs

1. Place design netlist in `designs/` as `<name>_mapped.json`
2. Add design name to `DESIGNS` list in Makefile
3. Run `make validate DESIGN=<name>`

### Modifying Fabric

1. Edit files in `fabric/` directory
2. Regenerate visualization: `make visualize`

---

## Phase 1 Complete ✅

**Deliverables:**
- ✅ Design validation with utilization reports
- ✅ Fabric visualization
- ✅ All 4 test designs validated
- ✅ Clean project structure
- ✅ Build automation

---

## Contact

For questions about this implementation, see code comments or run `make help`.
