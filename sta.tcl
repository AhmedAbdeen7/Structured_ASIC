#!/usr/bin/env openroad
# Phase 5: Static Timing Analysis Script
#
# Generic Tcl script for OpenROAD that performs STA:
# - Loads LIB, _renamed.v, .spef, and .sdc files
# - Runs report_timing -setup -n 100
# - Runs report_timing -hold -n 100
# - Runs report_clock_skew
#
# Uses environment variables:
#   $::env(DESIGN_NAME) - Design name (e.g., "6502")
#   $::env(LIB_FILE) - Path to Liberty file (default: fabric/fabric.lib)
#   $::env(VERILOG_FILE) - Path to Verilog file (default: build/$DESIGN_NAME/${DESIGN_NAME}_renamed.v)
#   $::env(SPEF_FILE) - Path to SPEF file (default: build/$DESIGN_NAME/${DESIGN_NAME}.spef)
#   $::env(SDC_FILE) - Path to SDC file (default: build/$DESIGN_NAME/${DESIGN_NAME}.sdc)
#
# Usage:
#   export DESIGN_NAME=6502
#   openroad sta.tcl

# Check required environment variable
if {![info exists ::env(DESIGN_NAME)]} {
    puts "Error: DESIGN_NAME environment variable not set"
    puts "Usage: export DESIGN_NAME=<design_name>"
    puts "       openroad sta.tcl"
    exit 1
}

set design_name $::env(DESIGN_NAME)

# Set default file paths if not provided
if {![info exists ::env(LIB_FILE)]} {
    set ::env(LIB_FILE) "fabric/fabric.lib"
}

if {![info exists ::env(VERILOG_FILE)]} {
    set ::env(VERILOG_FILE) "build/${design_name}/${design_name}_renamed.v"
}

if {![info exists ::env(SPEF_FILE)]} {
    set ::env(SPEF_FILE) "build/${design_name}/${design_name}.spef"
}

if {![info exists ::env(SDC_FILE)]} {
    set ::env(SDC_FILE) "build/${design_name}/${design_name}.sdc"
}

puts "================================================================================"
puts "OpenROAD Static Timing Analysis"
puts "Design: $design_name"
puts "================================================================================"
puts "Liberty file: $::env(LIB_FILE)"
puts "Verilog file: $::env(VERILOG_FILE)"
puts "SPEF file:    $::env(SPEF_FILE)"
puts "SDC file:     $::env(SDC_FILE)"
puts "================================================================================"

# Check if files exist
if {![file exists $::env(LIB_FILE)]} {
    puts "Error: Liberty file not found: $::env(LIB_FILE)"
    exit 1
}

if {![file exists $::env(VERILOG_FILE)]} {
    puts "Error: Verilog file not found: $::env(VERILOG_FILE)"
    puts "  Run rename.py first to generate the renamed Verilog file"
    exit 1
}

if {![file exists $::env(SDC_FILE)]} {
    puts "Error: SDC file not found: $::env(SDC_FILE)"
    puts "  Run create_sdc.py first to generate the SDC file"
    exit 1
}

# Note: SPEF file is optional (may not exist if routing hasn't been done)
if {![file exists $::env(SPEF_FILE)]} {
    puts "Warning: SPEF file not found: $::env(SPEF_FILE)"
    puts "  STA will run without parasitics (pre-route timing)"
}

# Initialize OpenROAD
puts "\n=== Initializing OpenROAD ==="
read_liberty $::env(LIB_FILE)
puts "  Read Liberty file"

read_verilog $::env(VERILOG_FILE)
puts "  Read Verilog file"

# Link design
puts "\n=== Linking Design ==="
link_design $design_name
puts "  Design linked"

# Read SDC constraints
puts "\n=== Reading SDC Constraints ==="
read_sdc $::env(SDC_FILE)
puts "  Read SDC file"

# Read SPEF if it exists
if {[file exists $::env(SPEF_FILE)]} {
    puts "\n=== Reading Parasitics ==="
    read_spef $::env(SPEF_FILE)
    puts "  Read SPEF file"
} else {
    puts "\n=== Skipping SPEF (pre-route timing) ==="
    puts "  No parasitics loaded - using wire load models"
}

# Perform timing analysis
puts "\n=== Performing Static Timing Analysis ==="

# Report setup timing (worst 100 paths)
puts "\n--- Setup Timing Report (worst 100 paths) ---"
report_timing -setup -n 100

# Report hold timing (worst 100 paths)
puts "\n--- Hold Timing Report (worst 100 paths) ---"
report_timing -hold -n 100

# Report clock skew
puts "\n--- Clock Skew Report ---"
report_clock_skew

# Additional summary reports
puts "\n=== Timing Summary ==="
report_timing_summary
report_checks -path_delay min_max
report_power

puts "\n================================================================================"
puts "Static Timing Analysis Complete"
puts "================================================================================"

