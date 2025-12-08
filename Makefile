# Makefile for Phase 1: Database, Validation, & Visualization
# Phase 2: Placement
# ==============================================================================
# Usage:
#   make validate DESIGN=6502     # Validate a specific design
#   make visualize                # Generate fabric layout plot
#   make place DESIGN=6502         # Place a design on the fabric
#   make all_designs              # Validate all designs + visualize
#   make clean                    # Clean generated files
# ==============================================================================

# Default design name
DESIGN ?= 6502

# Available designs
DESIGNS = 6502 aes_128 arith z80

# Directories
SRC_DIR = src
BUILD_DIR = build
FABRIC_DIR = fabric
DESIGNS_DIR = designs

# Input files
FABRIC_YAML = $(FABRIC_DIR)/fabric.yaml
FABRIC_CELLS_YAML = $(FABRIC_DIR)/fabric_cells.yaml
PINS_YAML = $(FABRIC_DIR)/pins.yaml
DESIGN_JSON = $(DESIGNS_DIR)/$(DESIGN)_mapped.json

# Output files
FABRIC_LAYOUT = $(BUILD_DIR)/fabric_layout.png

# Python interpreter
PYTHON = python

# ==============================================================================
# Phase 1 Targets
# ==============================================================================

.PHONY: all
all: all_designs

.PHONY: validate
validate: $(DESIGN_JSON)
	@echo ""
	@echo "================================================================================"
	@echo "VALIDATING DESIGN: $(DESIGN)"
	@echo "================================================================================"
	$(PYTHON) $(SRC_DIR)/validator.py $(DESIGN)

.PHONY: visualize
visualize: $(FABRIC_LAYOUT)

$(FABRIC_LAYOUT): $(FABRIC_YAML) $(FABRIC_CELLS_YAML) $(PINS_YAML) $(SRC_DIR)/visualize.py | $(BUILD_DIR)
	@echo ""
	@echo "================================================================================"
	@echo "GENERATING FABRIC LAYOUT VISUALIZATION"
	@echo "================================================================================"
	$(PYTHON) $(SRC_DIR)/visualize.py

.PHONY: place
place: $(DESIGN_JSON)
	@echo ""
	@echo "================================================================================"
	@echo "PLACING DESIGN: $(DESIGN)"
	@echo "================================================================================"
	$(PYTHON) $(SRC_DIR)/placer.py $(DESIGN)

.PHONY: eco
eco: $(BUILD_DIR)/$(DESIGN)/$(DESIGN)_placement.json
	@echo ""
	@echo "================================================================================"
	@echo "GENERATING ECO: CTS & Power-Down Tie-Off for $(DESIGN)"
	@echo "================================================================================"
	$(PYTHON) $(SRC_DIR)/eco_generator.py $(DESIGN)
	@echo ""
	@echo "Generating CTS visualization..."
	$(PYTHON) $(SRC_DIR)/visualize.py cts $(DESIGN)

$(BUILD_DIR):
	@mkdir -p $(BUILD_DIR)

.PHONY: all_designs
all_designs:
	@echo ""
	@echo "================================================================================"
	@echo "PHASE 1: VALIDATING ALL DESIGNS"
	@echo "================================================================================"
	@for design in $(DESIGNS); do \
		echo ""; \
		echo ">>> Processing: $$design"; \
		$(MAKE) validate DESIGN=$$design || exit 1; \
	done
	@echo ""
	@$(MAKE) visualize
	@echo ""
	@echo "================================================================================"
	@echo "PHASE 1 COMPLETE - ALL DESIGNS VALIDATED"
	@echo "================================================================================"
	@echo "Validated designs:"
	@for design in $(DESIGNS); do \
		echo "  - $$design"; \
	done
	@echo ""
	@echo "Generated: $(FABRIC_LAYOUT)"
	@echo ""

# ==============================================================================
# Utility Targets
# ==============================================================================

.PHONY: clean
clean:
	@echo "Cleaning generated files..."
	-rm -rf $(BUILD_DIR)
	-rm -f *.pyc
	-rm -rf __pycache__
	-rm -rf $(SRC_DIR)/__pycache__
	@echo "[OK] Clean complete"

.PHONY: help
help:
	@echo "Phase 1: Database, Validation, & Visualization"
	@echo "=============================================="
	@echo ""
	@echo "Available Commands:"
	@echo "  make validate DESIGN=<name>   - Validate a design on the fabric"
	@echo "  make visualize                - Generate fabric layout plot"
	@echo "  make place DESIGN=<name>      - Place a design on the fabric"
	@echo "  make eco DESIGN=<name>       - Generate CTS and ECO netlist"
	@echo "  make all_designs              - Validate all designs + visualize"
	@echo "  make clean                    - Remove generated files"
	@echo "  make help                     - Show this help message"
	@echo ""
	@echo "Available Designs:"
	@for design in $(DESIGNS); do \
		echo "  - $$design"; \
	done
	@echo ""
	@echo "Examples:"
	@echo "  make validate DESIGN=6502     # Validate 6502 design"
	@echo "  make place DESIGN=6502        # Place 6502 design"
	@echo "  make eco DESIGN=6502          # Generate CTS and ECO for 6502"
	@echo "  make all_designs              # Complete Phase 1 workflow"
	@echo ""
	@echo "Project Structure:"
	@echo "  src/         - Source code (validators, parsers)"
	@echo "  build/       - Generated outputs (PNGs, reports)"
	@echo "  fabric/      - Platform files (YAML, LIB)"
	@echo "  designs/     - Design netlists (JSON)"
	@echo ""

# ==============================================================================
# File Dependency Checks
# ==============================================================================

$(DESIGN_JSON):
	@echo "Error: Design file not found: $(DESIGN_JSON)"
	@echo "Available designs: $(DESIGNS)"
	@exit 1

$(FABRIC_YAML):
	@echo "Error: Fabric file not found: $(FABRIC_YAML)"
	@exit 1

$(FABRIC_CELLS_YAML):
	@echo "Error: Fabric cells file not found: $(FABRIC_CELLS_YAML)"
	@exit 1

$(PINS_YAML):
	@echo "Error: Pins file not found: $(PINS_YAML)"
	@exit 1
