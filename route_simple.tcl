#!/usr/bin/env openroad
# Simplified routing script - reload placed DEF and route

set design_name $::env(DESIGN_NAME)

puts "================================================================================"
puts "OpenROAD Simple Routing Script"
puts "Design: $design_name"
puts "================================================================================"

# Read LEF files
puts "\n=== Reading LEF Files ==="
read_lef $::env(TECH_LEF_FILE)
read_lef $::env(LEF_FILE)
puts "  LEF files read"

# Read Liberty
read_liberty $::env(LIB_FILE)
puts "  Liberty file read"

# Read DEF with placements
puts "\n=== Reading DEF ==="
read_def $::env(DEF_FILE)
puts "  DEF read - design created with placements"

# Read Verilog for connectivity
puts "\n=== Reading Verilog ==="
read_verilog $::env(VERILOG_FILE)
puts "  Verilog read"

# Check statistics
puts "\n=== Design Statistics ==="
set all_nets [get_nets *]
puts "  Total nets: [llength $all_nets]"
flush stdout

# Set routing layers
puts "\n=== Setting Routing Layers ==="
set_routing_layers -signal met2-met4
puts "  Routing layers: met2-met4"

# Try global routing
puts "\n=== Global Routing ==="
flush stdout

if {[catch {
    global_route -guide_file /tmp/${design_name}_route.guide \
                 -verbose
} err]} {
    puts "  ERROR: Global routing failed: $err"
    puts "  Error info: $::errorInfo"
} else {
    puts "  Global routing completed!"
    
    # Try detailed routing
    puts "\n=== Detailed Routing ==="
    flush stdout
    if {[catch {
        detailed_route -guide /tmp/${design_name}_route.guide \
                       -verbose 1
    } err]} {
        puts "  ERROR: Detailed routing failed: $err"
    } else {
        puts "  Detailed routing completed!"
    }
}

# Save output
puts "\n=== Saving Output ==="
set output_def "/tmp/${design_name}_routed.def"
write_def $output_def
puts "  Saved: $output_def"

puts "\n================================================================================"
puts "Complete"
puts "================================================================================"

