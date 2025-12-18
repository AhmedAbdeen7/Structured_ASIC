#!/usr/bin/env openroad
# Working routing script

set design_name $::env(DESIGN_NAME)
puts "=== Starting routing for $design_name ==="

# Read LEF files
puts "Reading LEF files..."
if {[info exists ::env(TECH_LEF)]} {
    read_lef $::env(TECH_LEF)
}
foreach lef [split $::env(LEF_FILES) " "] {
    read_lef $lef
}

# Read Liberty
puts "Reading Liberty..."
foreach lib [split $::env(LIB_FILES) " "] {
    read_liberty $lib
}

# Read DEF - contains die area, pins, placements, AND connectivity (NETS section)
puts "Reading DEF..."
read_def $::env(DEF_FILE)

# Skip read_verilog - DEF has everything we need

# Make tracks
puts "Initializing tracks..."
make_tracks

# Global routing
puts "Starting global routing..."
set_routing_layers -signal met2-met4
global_route -verbose

# Detailed routing
puts "Starting detailed routing..."
detailed_route -verbose 1

# Save outputs
puts "Saving outputs..."

# Set default output directory if not specified
if {![info exists ::env(OUTPUT_DIR)]} {
    set ::env(OUTPUT_DIR) "/tmp/out"
}
file mkdir $::env(OUTPUT_DIR)

write_def $::env(OUTPUT_DIR)/${design_name}_routed.def
write_db $::env(OUTPUT_DIR)/${design_name}_routed.odb

puts "=== Routing complete ==="
puts "Output files saved to: $::env(OUTPUT_DIR)"

