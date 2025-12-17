# sta.tcl - Static Timing Analysis script for OpenROAD

# Get design name from environment variable
set DESIGN_NAME $::env(DESIGN_NAME)
if {![info exists DESIGN_NAME]} {
  puts "Error: DESIGN_NAME environment variable not set."
  exit 1
}

# Define paths
set BUILD_DIR [file join "build" $DESIGN_NAME]
set DESIGN_FILE_PREFIX [file join $BUILD_DIR $DESIGN_NAME]
set FABRIC_DIR "fabric"

set VERILOG_FILE "${DESIGN_FILE_PREFIX}_renamed.v"

# Extract top-level module name from Verilog file
set fp [open $VERILOG_FILE r]
set verilog_content [read $fp]
close $fp

set top_module_name ""
if {[regexp {\s*module\s+([a-zA-Z_][a-zA-Z0-9_]*)} $verilog_content dummy top_module_name]} {
  puts "Detected top-level module: $top_module_name"
} else {
  puts "Error: Could not detect top-level module in $VERILOG_FILE. Assuming $DESIGN_NAME."
  set top_module_name $DESIGN_NAME
}

# Check if required files exist
if {![file exists [file join $FABRIC_DIR "sky130_fd_sc_hd__tt_025C_1v80.lib"]]} {
  puts "Error: Liberty file not found at [file join $FABRIC_DIR "sky130_fd_sc_hd__tt_025C_1v80.lib"]"
  exit 1
}
if {![file exists $VERILOG_FILE]} {
  puts "Error: Renamed Verilog file not found at $VERILOG_FILE"
  exit 1
}
if {![file exists "${DESIGN_FILE_PREFIX}.spef"]} {
  puts "Error: SPEF file not found at ${DESIGN_FILE_PREFIX}.spef"
  exit 1
}
if {![file exists "${DESIGN_FILE_PREFIX}.sdc"]} {
  puts "Error: SDC file not found at ${DESIGN_FILE_PREFIX}.sdc"
  exit 1
}

puts "Loading files for $DESIGN_NAME timing analysis..."

# Load Liberty files
read_liberty [file join $FABRIC_DIR "sky130_fd_sc_hd__tt_025C_1v80.lib"]

# Load Verilog netlist
read_verilog $VERILOG_FILE

# Load SPEF (Standard Parasitic Exchange Format)
read_spef "${DESIGN_FILE_PREFIX}.spef"

# Load SDC (Synopsys Design Constraints)
read_sdc "${DESIGN_FILE_PREFIX}.sdc"

# Link design
link_design $top_module_name

puts "Performing timing analysis..."

# Report setup timing
report_timing -setup -n 100 > "${DESIGN_FILE_PREFIX}_setup.rpt"
puts "Generated setup timing report: ${DESIGN_FILE_PREFIX}_setup.rpt"

# Report hold timing
report_timing -hold -n 100 > "${DESIGN_FILE_PREFIX}_hold.rpt"
puts "Generated hold timing report: ${DESIGN_FILE_PREFIX}_hold.rpt"

# Report clock skew
report_clock_skew > "${DESIGN_FILE_PREFIX}_clock_skew.rpt"
puts "Generated clock skew report: ${DESIGN_FILE_PREFIX}_clock_skew.rpt"

puts "Timing analysis complete for $DESIGN_NAME."
exit 0
