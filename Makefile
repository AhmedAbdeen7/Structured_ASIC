# Makefile for Structured ASIC PnR Flow
# Phases 1, 2, and 3: Validation, Placement, CTS & ECO
# ==============================================================================
# Usage:
#   make all                    # Run complete flow for all designs
#   make validate DESIGN=6502   # Validate a specific design
#   make place DESIGN=6502      # Place a design (greedy + SA)
#   make eco DESIGN=6502        # Generate CTS and ECO netlist
#   make visualize              # Generate fabric layout plot
#   make clean                  # Clean generated files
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

# Output files (Phase 1)
FABRIC_LAYOUT = $(BUILD_DIR)/fabric_layout.png

# Output files (Phase 2) - per design
PLACEMENT_JSON = $(BUILD_DIR)/$(DESIGN)/$(DESIGN)_placement.json
PLACEMENT_MAP = $(BUILD_DIR)/$(DESIGN)/$(DESIGN).map
SA_PLACEMENT_JSON = $(BUILD_DIR)/$(DESIGN)/$(DESIGN)_simulated_annealing_placement.json
SA_PLACEMENT_MAP = $(BUILD_DIR)/$(DESIGN)/$(DESIGN).map
DENSITY_HEATMAP = $(BUILD_DIR)/$(DESIGN)/$(DESIGN)_density.png
NET_HISTOGRAM = $(BUILD_DIR)/$(DESIGN)/$(DESIGN)_net_length.png

# Output files (Phase 3) - per design
FINAL_VERILOG = $(BUILD_DIR)/$(DESIGN)/$(DESIGN)_final.v
FINAL_MAP = $(BUILD_DIR)/$(DESIGN)/$(DESIGN).map
CTS_VISUALIZATION = $(BUILD_DIR)/$(DESIGN)/$(DESIGN)_cts_tree.png

# Output files (Phase 4) - per design
RENAMED_VERILOG = $(BUILD_DIR)/$(DESIGN)/$(DESIGN)_renamed.v
DESIGN_SDC = $(BUILD_DIR)/$(DESIGN)/$(DESIGN).sdc

# Output files (Phase 4/5 - Routing & STA) - per design
FIXED_DEF = $(BUILD_DIR)/$(DESIGN)/$(DESIGN)_fixed.def
ROUTED_DEF = $(BUILD_DIR)/$(DESIGN)/$(DESIGN)_routed.def
SPEF_FILE = $(BUILD_DIR)/$(DESIGN)/$(DESIGN).spef
SETUP_REPORT = $(BUILD_DIR)/$(DESIGN)/$(DESIGN)_setup.rpt
HOLD_REPORT = $(BUILD_DIR)/$(DESIGN)/$(DESIGN)_hold.rpt
CLOCK_SKEW_REPORT = $(BUILD_DIR)/$(DESIGN)/$(DESIGN)_clock_skew.rpt

# Python interpreter
PYTHON = python

# ==============================================================================
# Main Targets
# ==============================================================================

.PHONY: all
all: all_phases
	@echo ""
	@echo "================================================================================"
	@echo "COMPLETE FLOW FINISHED FOR ALL DESIGNS"
	@echo "================================================================================"

.PHONY: all_phases
all_phases: phase1_all phase2_all phase3_all phase4_all phase_4_5_all
	@echo ""
	@echo "All phases complete for all designs!"

# ==============================================================================
# Phase 1: Validation & Visualization
# ==============================================================================

.PHONY: phase1_all
phase1_all: validate_all visualize

.PHONY: validate_all
validate_all: $(FABRIC_YAML) $(FABRIC_CELLS_YAML) $(PINS_YAML)
	@echo ""
	@echo "================================================================================"
	@echo "PHASE 1: VALIDATING ALL DESIGNS"
	@echo "================================================================================"
	@for design in $(DESIGNS); do \
		echo ""; \
		echo ">>> Validating: $$design"; \
		$(MAKE) validate DESIGN=$$design || exit 1; \
	done
	@echo ""
	@echo "================================================================================"
	@echo "PHASE 1 COMPLETE - ALL DESIGNS VALIDATED"
	@echo "================================================================================"

.PHONY: validate
validate: $(DESIGN_JSON) $(FABRIC_YAML) $(FABRIC_CELLS_YAML) $(PINS_YAML)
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

# ==============================================================================
# Phase 2: Placement (Greedy + Simulated Annealing)
# ==============================================================================

.PHONY: phase2_all
phase2_all: place_all sa_all visualize_placement_all
	@echo ""
	@echo "================================================================================"
	@echo "PHASE 2 COMPLETE - ALL DESIGNS PLACED"
	@echo "================================================================================"

.PHONY: place_all
place_all: validate_all
	@echo ""
	@echo "================================================================================"
	@echo "PHASE 2A: GREEDY PLACEMENT FOR ALL DESIGNS"
	@echo "================================================================================"
	@for design in $(DESIGNS); do \
		echo ""; \
		echo ">>> Placing: $$design"; \
		$(MAKE) place DESIGN=$$design || exit 1; \
	done

.PHONY: place
place: $(DESIGN_JSON) $(FABRIC_YAML) $(FABRIC_CELLS_YAML) $(PINS_YAML) | $(BUILD_DIR)/$(DESIGN)
	@echo ""
	@echo "================================================================================"
	@echo "PLACING DESIGN: $(DESIGN)"
	@echo "================================================================================"
	$(PYTHON) $(SRC_DIR)/placer.py $(DESIGN)

.PHONY: sa_all
sa_all: place_all
	@echo ""
	@echo "================================================================================"
	@echo "PHASE 2B: SIMULATED ANNEALING FOR ALL DESIGNS"
	@echo "================================================================================"
	@for design in $(DESIGNS); do \
		echo ""; \
		echo ">>> Optimizing: $$design"; \
		$(MAKE) sa DESIGN=$$design || exit 1; \
	done

.PHONY: sa
sa: $(DESIGN_JSON) $(FABRIC_YAML) $(FABRIC_CELLS_YAML) | $(BUILD_DIR)/$(DESIGN)
	@if [ ! -f $(BUILD_DIR)/$(DESIGN)/$(DESIGN).map ] && [ ! -f $(BUILD_DIR)/$(DESIGN)/$(DESIGN)_placement.json ]; then \
		echo "Error: No placement file found for $(DESIGN)"; \
		echo "Run 'make place DESIGN=$(DESIGN)' first"; \
		exit 1; \
	fi
	@echo ""
	@echo "================================================================================"
	@echo "SIMULATED ANNEALING OPTIMIZATION: $(DESIGN)"
	@echo "================================================================================"
	$(PYTHON) $(SRC_DIR)/simulated_annealing.py $(DESIGN)

.PHONY: visualize_placement_all
visualize_placement_all: sa_all
	@echo ""
	@echo "================================================================================"
	@echo "PHASE 2C: GENERATING PLACEMENT VISUALIZATIONS"
	@echo "================================================================================"
	@for design in $(DESIGNS); do \
		echo ""; \
		echo ">>> Visualizing placement: $$design"; \
		$(MAKE) visualize_placement DESIGN=$$design || exit 1; \
	done

.PHONY: visualize_placement
visualize_placement: $(DESIGN_JSON) | $(BUILD_DIR)/$(DESIGN)
	@if [ ! -f $(BUILD_DIR)/$(DESIGN)/$(DESIGN).map ] && [ ! -f $(BUILD_DIR)/$(DESIGN)/$(DESIGN)_placement.json ]; then \
		echo "Error: No placement file found for $(DESIGN)"; \
		echo "Run 'make place DESIGN=$(DESIGN)' first"; \
		exit 1; \
	fi
	@echo ""
	@echo "================================================================================"
	@echo "GENERATING PLACEMENT VISUALIZATIONS: $(DESIGN)"
	@echo "================================================================================"
	@if [ -f visualize_placement_standalone.py ]; then \
		$(PYTHON) visualize_placement_standalone.py $(DESIGN); \
	else \
		echo "Note: visualize_placement_standalone.py not found, skipping placement visualizations"; \
	fi

# ==============================================================================
# SA Analysis & Export
# ==============================================================================

.PHONY: analyze-sa
analyze-sa: $(DESIGN_JSON) $(FABRIC_YAML) $(FABRIC_CELLS_YAML) run_sa_experiments.py plot_sa_experiments.py | $(BUILD_DIR)/$(DESIGN)
	@echo ""
	@echo "================================================================================"
	@echo "SA ANALYSIS: Running experiments and exporting results for $(DESIGN)"
	@echo "================================================================================"
	$(PYTHON) run_sa_experiments.py $(DESIGN) --num-experiments 15 --min-sa-improvement 5
	$(PYTHON) plot_sa_experiments.py $(DESIGN)

.PHONY: analyze-sa-all
analyze-sa-all:
	@echo ""
	@echo "================================================================================"
	@echo "SA ANALYSIS: Running for all designs"
	@echo "================================================================================"
	@for design in $(DESIGNS); do \
		echo ""; \
		echo ">>> Analyzing: $$design"; \
		$(MAKE) analyze-sa DESIGN=$$design || exit 1; \
	done

.PHONY: export-sa
export-sa: $(DESIGN_JSON) | $(BUILD_DIR)/$(DESIGN)
	@if [ ! -f $(BUILD_DIR)/$(DESIGN)/$(DESIGN)_sa_experiments.json ]; then \
		echo "Error: No SA experiment results found for $(DESIGN)"; \
		echo "Run 'make analyze-sa DESIGN=$(DESIGN)' first"; \
		exit 1; \
	fi
	@echo ""
	@echo "================================================================================"
	@echo "EXPORTING SA RESULTS: $(DESIGN)"
	@echo "================================================================================"
	$(PYTHON) export_sa_analysis.py $(DESIGN) --export-only

# ==============================================================================
# Phase 3: CTS & ECO Generation
# ==============================================================================

.PHONY: phase3_all
phase3_all: eco_all
	@echo ""
	@echo "================================================================================"
	@echo "PHASE 3 COMPLETE - ALL DESIGNS HAVE CTS & ECO"
	@echo "================================================================================"

.PHONY: eco_all
eco_all: sa_all
	@echo ""
	@echo "================================================================================"
	@echo "PHASE 3: GENERATING CTS & ECO FOR ALL DESIGNS"
	@echo "================================================================================"
	@for design in $(DESIGNS); do \
		echo ""; \
		echo ">>> Generating ECO: $$design"; \
		$(MAKE) eco DESIGN=$$design || exit 1; \
	done

.PHONY: eco
eco: $(DESIGN_JSON) $(FABRIC_YAML) $(FABRIC_CELLS_YAML) | $(BUILD_DIR)/$(DESIGN)
	@if [ ! -f $(BUILD_DIR)/$(DESIGN)/$(DESIGN).map ] && [ ! -f $(BUILD_DIR)/$(DESIGN)/$(DESIGN)_placement.json ] && [ ! -f $(BUILD_DIR)/$(DESIGN)/$(DESIGN)_simulated_annealing_placement.json ]; then \
		echo "Error: No placement file found for $(DESIGN)"; \
		echo "Run 'make place DESIGN=$(DESIGN)' or 'make sa DESIGN=$(DESIGN)' first"; \
		exit 1; \
	fi
	@echo ""
	@echo "================================================================================"
	@echo "GENERATING ECO: CTS & Power-Down Tie-Off for $(DESIGN)"
	@echo "================================================================================"
	$(PYTHON) $(SRC_DIR)/eco_generator.py $(DESIGN)
	@echo ""
	@echo "Generating CTS visualization..."
	$(PYTHON) $(SRC_DIR)/visualize.py cts $(DESIGN)

# ==============================================================================
# Phase 4: Renaming & SDC Generation
# ==============================================================================

.PHONY: phase4_all
phase4_all: rename_all sdc_all
	@echo ""
	@echo "================================================================================"
	@echo "PHASE 4 COMPLETE - ALL DESIGNS RENAMED & SDC GENERATED"
	@echo "================================================================================"

.PHONY: rename_all
rename_all: eco_all
	@echo ""
	@echo "================================================================================"
	@echo "PHASE 4A: RENAMING VERILOG INSTANCES FOR ALL DESIGNS"
	@echo "================================================================================"
	@for design in $(DESIGNS); do \
		echo ""; \
		echo ">>> Renaming: $$design"; \
		$(MAKE) rename DESIGN=$$design || exit 1; \
	done

.PHONY: rename
rename: $(FINAL_VERILOG) $(FINAL_MAP) rename.py | $(BUILD_DIR)/$(DESIGN)
	@echo ""
	@echo "================================================================================"
	@echo "RENAMING VERILOG INSTANCES: $(DESIGN)"
	@echo "================================================================================"
	$(PYTHON) rename.py $(DESIGN)

.PHONY: sdc_all
sdc_all: rename_all
	@echo ""
	@echo "================================================================================"
	@echo "PHASE 4B: GENERATING SDC FILES FOR ALL DESIGNS"
	@echo "================================================================================"
	@for design in $(DESIGNS); do \
		echo ""; \
		echo ">>> Generating SDC: $$design"; \
		$(MAKE) sdc DESIGN=$$design || exit 1; \
	done

.PHONY: sdc
sdc: $(RENAMED_VERILOG) create_sdc.py | $(BUILD_DIR)/$(DESIGN)
	@echo ""
	@echo "================================================================================"
	@echo "GENERATING SDC FILE: $(DESIGN)"
	@echo "================================================================================"
	$(PYTHON) create_sdc.py $(DESIGN)

# ==============================================================================
# Phase 4 & 5: Routing & STA
# ==============================================================================

.PHONY: phase_4_5_all
phase_4_5_all: make_def_all route_all sta_all
	@echo ""
	@echo "================================================================================"
	@echo "PHASE 4 & 5 COMPLETE - ALL DESIGNS ROUTED & STA PERFORMED"
	@echo "================================================================================"

.PHONY: make_def_all
make_def_all: sdc_all
	@echo ""
	@echo "================================================================================"
	@echo "PHASE 4A: GENERATING DEF FILES FOR ALL DESIGNS"
	@echo "================================================================================"
	@for design in $(DESIGNS); do \
		echo ""; \
		echo ">>> Generating DEF: $$design"; \
		$(MAKE) make_def DESIGN=$$design || exit 1; \
	done

.PHONY: make_def
make_def: $(FINAL_VERILOG) $(FINAL_MAP) make_def.py | $(BUILD_DIR)/$(DESIGN)
	@echo ""
	@echo "================================================================================"
	@echo "GENERATING DEF FILE: $(DESIGN)"
	@echo "================================================================================"
	$(PYTHON) make_def.py $(DESIGN)

.PHONY: route_all
route_all: make_def_all
	@echo ""
	@echo "================================================================================"
	@echo "PHASE 4B: ROUTING ALL DESIGNS"
	@echo "================================================================================"
	@for design in $(DESIGNS); do \
		echo ""; \
		echo ">>> Routing: $$design"; \
		$(MAKE) route DESIGN=$$design || exit 1; \
	done

.PHONY: route
route: $(FIXED_DEF) $(RENAMED_VERILOG) $(DESIGN_SDC) fabric/sky130_fd_sc_hd__tt_025C_1v80.lib route.tcl | $(BUILD_DIR)/$(DESIGN)
	@echo ""
	@echo "================================================================================"
	@echo "ROUTING DESIGN: $(DESIGN)"
	@echo "================================================================================"
	DESIGN_NAME=$(DESIGN) openroad -metrics -no_init -tcl route.tcl

.PHONY: sta_all
sta_all: route_all
	@echo ""
	@echo "================================================================================"
	@echo "PHASE 5: PERFORMING STA FOR ALL DESIGNS"
	@echo "================================================================================"
	@for design in $(DESIGNS); do \
		echo ""; \
		echo ">>> Performing STA: $$design"; \
		$(MAKE) sta DESIGN=$$design || exit 1; \
	done

.PHONY: sta
sta: $(ROUTED_DEF) $(RENAMED_VERILOG) $(SPEF_FILE) $(DESIGN_SDC) fabric/sky130_fd_sc_hd__tt_025C_1v80.lib sta.tcl | $(BUILD_DIR)/$(DESIGN)
	@echo ""
	@echo "================================================================================"
	@echo "PERFORMING STA: $(DESIGN)"
	@echo "================================================================================"
	DESIGN_NAME=$(DESIGN) openroad -metrics -no_init -tcl sta.tcl

# ==============================================================================
# Directory Creation
# ==============================================================================

$(BUILD_DIR):
	@mkdir -p $(BUILD_DIR)

$(BUILD_DIR)/$(DESIGN):
	@mkdir -p $(BUILD_DIR)/$(DESIGN)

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
	@echo "Structured ASIC PnR Flow - Makefile"
	@echo "===================================="
	@echo ""
	@echo "Main Targets:"
	@echo "  make all                    - Run complete flow (Phase 1+2+3) for all designs"
	@echo "  make phase1_all             - Validate all designs + generate fabric layout"
	@echo "  make phase2_all             - Place all designs (greedy + SA) + visualizations"
	@echo "  make phase3_all             - Generate CTS & ECO for all designs"
	@echo ""
	@echo "Single Design Targets:"
	@echo "  make validate DESIGN=<name> - Validate a design on the fabric"
	@echo "  make place DESIGN=<name>    - Place a design (greedy placer)"
	@echo "  make sa DESIGN=<name>       - Optimize placement with simulated annealing"
	@echo "  make eco DESIGN=<name>      - Generate CTS and ECO netlist"
	@echo "  make visualize              - Generate fabric layout plot"
	@echo "  make visualize_placement DESIGN=<name> - Generate density heatmap & histogram"
	@echo ""
	@echo "SA Analysis Targets:"
	@echo "  make analyze-sa DESIGN=<name>  - Run SA experiments & export Excel + graphs"
	@echo "  make analyze-sa-all            - Run SA analysis for all designs"
	@echo "  make export-sa DESIGN=<name>   - Export existing SA results to Excel"
	@echo ""
	@echo "Utility:"
	@echo "  make clean                  - Remove all generated files"
	@echo "  make help                   - Show this help message"
	@echo ""
	@echo "Available Designs:"
	@for design in $(DESIGNS); do \
		echo "  - $$design"; \
	done
	@echo ""
	@echo "Examples:"
	@echo "  make all                                    # Complete flow for all designs"
	@echo "  make validate DESIGN=6502                  # Validate 6502 design"
	@echo "  make place DESIGN=6502                     # Place 6502 design"
	@echo "  make sa DESIGN=6502                        # Optimize 6502 placement"
	@echo "  make eco DESIGN=6502                       # Generate CTS & ECO for 6502"
	@echo "  make analyze-sa DESIGN=6502                # Run SA analysis for 6502"
	@echo "  make phase2_all                            # Place all designs"
	@echo ""
	@echo "File Dependencies:"
	@echo "  Phase 1: Requires fabric/*.yaml and designs/*_mapped.json"
	@echo "  Phase 2: Requires Phase 1 complete, generates .map files"
	@echo "  Phase 3: Requires Phase 2 complete (.map files)"
	@echo ""
	@echo "SA Analysis Output (in build/<design>/):"
	@echo "  - sa_experiments.xlsx       - Excel with raw data & summary statistics"
	@echo "  - sa_*_vs_hpwl.png          - Parameter-specific HPWL graphs"
	@echo "  - sa_knob_analysis.png      - Runtime vs HPWL Pareto plot"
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

# Note: File dependency checks are handled inline in targets above
# to allow flexibility (greedy placement OR SA placement for eco target)
