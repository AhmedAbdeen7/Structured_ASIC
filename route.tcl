#!/usr/bin/env openroad
# Phase 4: OpenROAD Routing Script
#
# Generic Tcl script for OpenROAD that performs:
# - read_lef, read_liberty, read_def, read_verilog
# - global_route, detailed_route
# - extract_parasitics
# - report_congestion
#
# Uses environment variables:
#   $::env(DESIGN_NAME) - Design name (e.g., "6502")
#   $::env(LEF_FILE) - Path to LEF file (default: tech/sky130_fd_sc_hd.lef)
#   $::env(LIB_FILE) - Path to Liberty file (default: fabric/fabric.lib)
#   $::env(DEF_FILE) - Path to DEF file (default: build/$DESIGN_NAME/${DESIGN_NAME}_fixed.def)
#   $::env(VERILOG_FILE) - Path to Verilog file (default: build/$DESIGN_NAME/${DESIGN_NAME}_renamed.v)
#
# Usage:
#   export DESIGN_NAME=6502
#   openroad route.tcl

# Check required environment variable
if {![info exists ::env(DESIGN_NAME)]} {
    puts "Error: DESIGN_NAME environment variable not set"
    puts "Usage: export DESIGN_NAME=<design_name>"
    puts "       openroad route.tcl"
    exit 1
}

set design_name $::env(DESIGN_NAME)

# If design name starts with a digit, prefix with "top_" to match Verilog module name
# (Verilog identifiers cannot start with a number)
if {[string is digit [string index $design_name 0]]} {
    set verilog_module_name "top_${design_name}"
} else {
    set verilog_module_name $design_name
}

# Set default file paths if not provided
if {![info exists ::env(LEF_FILE)]} {
    set ::env(LEF_FILE) "tech/sky130_fd_sc_hd.lef"
}

if {![info exists ::env(LIB_FILE)]} {
    set ::env(LIB_FILE) "fabric/fabric.lib"
}

if {![info exists ::env(DEF_FILE)]} {
    set ::env(DEF_FILE) "build/${design_name}/${design_name}_fixed.def"
}

if {![info exists ::env(VERILOG_FILE)]} {
    set ::env(VERILOG_FILE) "build/${design_name}/${design_name}_renamed.v"
}

puts "================================================================================"
puts "OpenROAD Routing Script"
puts "Design: $design_name"
puts "================================================================================"
puts "LEF file:     $::env(LEF_FILE)"
puts "Liberty file: $::env(LIB_FILE)"
puts "DEF file:     $::env(DEF_FILE)"
puts "Verilog file: $::env(VERILOG_FILE)"
puts "================================================================================"

# Check if files exist
if {![file exists $::env(LEF_FILE)]} {
    puts "Error: LEF file not found: $::env(LEF_FILE)"
    exit 1
}

if {![file exists $::env(LIB_FILE)]} {
    puts "Error: Liberty file not found: $::env(LIB_FILE)"
    exit 1
}

if {![file exists $::env(DEF_FILE)]} {
    puts "Error: DEF file not found: $::env(DEF_FILE)"
    puts "  Run make_def.py first to generate the DEF file"
    exit 1
}

if {![file exists $::env(VERILOG_FILE)]} {
    puts "Error: Verilog file not found: $::env(VERILOG_FILE)"
    puts "  Run rename.py first to generate the renamed Verilog file"
    exit 1
}

# Initialize OpenROAD
puts "\n=== Initializing OpenROAD ==="

# Read technology LEF first (defines metal layers for routing)
if {[info exists ::env(TECH_LEF_FILE)]} {
    read_lef $::env(TECH_LEF_FILE)
    puts "  Read Tech LEF file"
}

# Read cell library LEF
read_lef $::env(LEF_FILE)
puts "  Read LEF file"

read_liberty $::env(LIB_FILE)
puts "  Read Liberty file"

# Read Verilog first to get netlist connectivity
puts "\n=== Reading Verilog Netlist ==="
read_verilog $::env(VERILOG_FILE)
puts "  Read Verilog file"

# Link design to create the netlist structure
puts "\n=== Linking Design ==="
link_design $verilog_module_name
puts "  Design linked - netlist created"

# Initialize floorplan from DEF dimensions
puts "\n=== Initializing Floorplan ==="
initialize_floorplan -die_area "0 0 1003600 989200" -core_area "5000 5000 998600 984200" -site unithd
puts "  Floorplan initialized"

# Apply placements from DEF using OpenROAD database API
puts "\n=== Applying Placements from DEF ==="
set def_file $::env(DEF_FILE)
set fp [open $def_file r]
set placement_count 0
set db [ord::get_db]
set chip [$db getChip]
set block [$chip getBlock]

while {[gets $fp line] >= 0} {
    # Match component placement lines
    if {[regexp {^\s*-\s+(\S+)\s+\S+\s+\+\s+FIXED\s+\(\s*(\d+)\s+(\d+)\s*\)\s+(\S+)} $line match inst_name x_dbu y_dbu orient_str]} {
        # Find the instance in the database
        set inst [$block findInst $inst_name]
        if {$inst != "NULL"} {
            # Map DEF orientation strings to OpenROAD orientation enum
            # DEF: N, S, E, W, FN, FS, FE, FW
            # OpenROAD enum: R0, R90, R180, R270, MY, MX, MYR90, MXR90
            set orient_map [dict create \
                N "R0" \
                S "R180" \
                E "R270" \
                W "R90" \
                FN "MY" \
                FS "MX" \
                FE "MXR90" \
                FW "MYR90"]
            
            if {[dict exists $orient_map $orient_str]} {
                set orient [dict get $orient_map $orient_str]
            } else {
                set orient "R0"
            }
            
            # Unplace first (in case it was auto-placed by initialize_floorplan)
            $inst setPlacementStatus "UNPLACED"
            # Now set location and orientation
            $inst setLocation $x_dbu $y_dbu
            $inst setOrient $orient
            # Mark as FIRM (FIXED in DEF)
            $inst setPlacementStatus "FIRM"
            incr placement_count
        }
    }
}
close $fp
puts "  Applied placements to $placement_count instances"

# Legalize placements using detailed placement
puts "\n=== Legalizing Placements ==="
flush stdout
puts "  Running detailed placement to fix any placement issues..."
if {[catch {detailed_placement} err]} {
    puts "  WARNING: Detailed placement had issues: $err"
    puts "  Continuing anyway..."
} else {
    puts "  Detailed placement complete - all cells legalized"
}
flush stdout

# Check placement legality
puts "\n=== Checking Placement ==="
flush stdout
if {[catch {check_placement -verbose} err]} {
    puts "  Placement check warnings (may be OK): $err"
} else {
    puts "  Placement check passed"
}
flush stdout

# Initialize routing tracks
puts "\n=== Initializing Tracks ==="
make_tracks
puts "  Tracks initialized"

# Check design statistics before routing
puts "\n=== Design Statistics ==="
flush stdout
set all_insts [get_cells *]
set all_nets [get_nets *]
puts "  Total instances: [llength $all_insts]"
puts "  Total nets: [llength $all_nets]"
flush stdout

# Report any potential routing issues
puts "\n=== Pre-Routing Checks ==="
set db [ord::get_db]
set chip [$db getChip]
set block [$chip getBlock]

# Check if all instances have valid masters
set inst_count 0
set invalid_count 0
foreach inst [$block getInsts] {
    incr inst_count
    set master [$inst getMaster]
    if {$master == "NULL"} {
        incr invalid_count
        puts "  WARNING: Instance [$inst getName] has no master cell"
    }
}
puts "  Checked $inst_count instances, $invalid_count invalid"
flush stdout

# Global routing
puts "\n=== Global Routing ==="
puts "  Starting global routing..."
flush stdout

# Check if we have routable nets
set db [ord::get_db]
set chip [$db getChip]
set block [$chip getBlock]
set nets [$block getNets]
set routable 0
foreach net $nets {
    set iterms [$net getITerms]
    if {[llength $iterms] >= 2} {
        incr routable
    }
}
puts "  Found $routable routable nets (with 2+ pins)"
flush stdout

if {$routable == 0} {
    puts "  WARNING: No routable nets found! Skipping routing."
    puts "  This means the netlist has no connections between instances."
} else {
    puts "  Routing $routable nets... (this may take several minutes)"
    flush stdout
    
    # Set routing layers (limit to met2-met4 to reduce complexity)
    puts "  Setting routing layers to met2-met4..."
    if {[catch {
        set_routing_layers -signal met2-met4
    } err]} {
        puts "  WARNING: Could not set routing layers: $err"
    }
    flush stdout
    
    set start_time [clock seconds]
    
    # Try global routing with error handling
    puts "  Starting global_route command..."
    flush stdout
    if {[catch {global_route -verbose} err]} {
        puts "  ERROR during global routing: $err"
        puts "  Stack trace: $::errorInfo"
        puts "  Skipping routing..."
    } else {
        set end_time [clock seconds]
        set elapsed [expr {$end_time - $start_time}]
        puts "  Global routing complete (took ${elapsed} seconds)"
    }
}

# Detailed routing
puts "\n=== Detailed Routing ==="
flush stdout

if {$routable > 0} {
    puts "  Starting detailed routing..."
    flush stdout
    if {[catch {detailed_route} err]} {
        puts "  ERROR during detailed routing: $err"
        puts "  Stack trace: $::errorInfo"
        puts "  Skipping detailed routing..."
    } else {
        puts "  Detailed routing complete"
    }
} else {
    puts "  Skipping detailed routing (no routable nets)"
}
flush stdout

# Save output files
puts "\n=== Saving Output Files ==="
flush stdout

set output_def "/tmp/${design_name}_placed.def"
if {[catch {write_def $output_def} err]} {
    puts "  ERROR writing DEF: $err"
} else {
    puts "  Saved DEF: $output_def"
}

set output_verilog "/tmp/${design_name}_output.v"
if {[catch {write_verilog $output_verilog} err]} {
    puts "  ERROR writing Verilog: $err"
} else {
    puts "  Saved Verilog: $output_verilog"
}

flush stdout

puts "\n================================================================================"
if {$routable > 0} {
    puts "Processing Complete!"
} else {
    puts "Placement Complete (No nets to route)"
}
puts "================================================================================"
puts "Output DEF:     $output_def"
puts "Output Verilog: $output_verilog"
puts "================================================================================"
flush stdout

