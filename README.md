# Structured ASIC Validation & Visualization Tool

This project is a validation and visualization tool that checks whether digital designs can fit on a structured ASIC fabric and shows how they map onto it. It was developed as part of the DD2 project and supports both command-line and Makefile-based workflows.

## Usage

The validator can be run directly with Python using commands like `python src/validator.py 6502` to check a specific design, or `python src/visualize.py` to generate a layout image of the entire ASIC fabric. The placer can be run with `python src/placer.py 6502` to place a design on the fabric. For convenience, the included Makefile provides shortcuts such as `make validate DESIGN=6502` to validate one design, `make place DESIGN=6502` to place a design, `make all_designs` to validate all designs and generate the visualization, and `make visualize` to produce the fabric layout only. There are also options to clean generated files or display help information.

## Project Structure

The project directory is organized into several main folders. The `src/` directory contains the Python source code, including modules for validation (`validator.py`), placement (`placer.py`), visualization (`visualize.py`), and parsing both design and fabric data (`parse_design.py` and `fabric_parser.py`). All generated outputs are placed in the `build/` directory, where the main results include the `fabric_layout.png` visualization and placement JSON files (e.g., `build/<design>/<design>_placement.json`). The `fabric/` folder holds the platform definition files, such as technology metadata (`fabric.yaml`), the list of 158,760 physical cells (`fabric_cells.yaml`), pin definitions (`pins.yaml`), and the timing library (`fabric.lib`). The `designs/` directory contains four example mapped netlists — 6502, AES-128, arithmetic, and Z80 — each stored as a JSON file. A Makefile at the top level automates common tasks, and this README provides usage details.

## Validation Results

When validated, all four test designs successfully passed. The arithmetic core used only 463 cells (about 0.3% utilization), the 6502 processor used 2,899 cells (1.8%), the Z80 used 9,144 cells (5.8%), and AES-128 was the largest with 85,819 cells, reaching 54.1% total utilization. AES-128 came closest to fabric limits, with around 95% of NAND2 and 91% of OR2 resources used, but still passed validation.

## Output

The validator prints detailed output to the console, including cell utilization per type, a logic vs. infrastructure breakdown, and a final pass/fail status with any errors. The visualization module generates a large image (`build/fabric_layout.png`) roughly 8000 pixels wide, showing all 158,760 cells color-coded by type, along with the 122 I/O pins, die and core boundaries, a legend, and scale information.

## Fabric Specifications

The ASIC fabric itself is based on the SkyWater 130nm technology (sky130_fd_sc_hd). It has a die area of 993.6 by 979.2 micrometers, arranged in a 36×90 tile grid. There are a total of 158,760 standard cells: about 30.6% NAND2, 16.3% OR2, 8.2% inverters, 6.1% buffers, 4.1% flip-flops, and the remaining 34.7% used for infrastructure. The fabric also provides 122 I/O pins, distributed roughly evenly on all sides.

## Dependencies

The project requires Python 3.8 or newer and depends on several packages:
- **PyYAML** for parsing the YAML-based fabric definitions
- **Pillow** for generating the PNG visualization
- **NumPy** for optimized vectorized distance calculations in the placer
- **Pandas** for efficient slot management and filtering in the placer

All dependencies can be installed with:
```bash
pip install pyyaml pillow numpy pandas
```

## Extending the Project

Adding new designs is simple: place the mapped design JSON file into the `designs/` folder, update the DESIGNS list in the Makefile, and run `make validate DESIGN=<name>`. If the fabric configuration changes, the visualization can be regenerated anytime by running `make visualize`.

## Status

Phase 1 is now complete, with all initial goals achieved: full design validation with utilization reports, working visualization of the structured ASIC, validation of four benchmark designs, a clean and organized project structure, and automated build support through the Makefile.
