#!/usr/bin/env openroad
# Generic routing script for any design that already has a DEF with nets.
# Usage:
#   export DESIGN=<design>
#   # ensure /tmp/${DESIGN}_placed.def exists (placement + nets)
#   openroad route_generic.tcl

if {![info exists env(DESIGN)]} {
  puts "ERROR: env(DESIGN) not set"
  exit 1
}
set design $env(DESIGN)
set def_file /tmp/${design}_placed.def
set out_prefix /tmp/out/${design}

puts "=========================================="
puts "Routing design: $design"
puts "DEF: $def_file"
puts "Outputs: ${out_prefix}_routed.[def|odb]"
puts "=========================================="

# LEFs (technology + merged stdcells)
read_lef /OpenROAD-flow-scripts/flow/platforms/sky130hd/lef/sky130_fd_sc_hd.tlef
read_lef /OpenROAD-flow-scripts/flow/platforms/sky130hd/lef/sky130_fd_sc_hd_merged.lef

# Read DEF with placement + nets
read_def $def_file

# Wire RC (simple defaults)
set_wire_rc -signal -layer met2
set_wire_rc -clock -layer met5

# Global routing
puts "=== GLOBAL ROUTING ==="
set_routing_layers -signal met1-met5
set_global_routing_layer_adjustment met1-met5 0.5
set_routing_alpha 0.65
global_route -verbose -allow_congestion
# Optional: write guides if needed by your build
# write_guides ${out_prefix}.guide

# Detailed routing
puts "=== DETAILED ROUTING ==="
detailed_route \
  -output_drc ${out_prefix}_route.drc \
  -output_maze ${out_prefix}_route.maze \
  -verbose 1

# Outputs
puts "=== WRITING OUTPUTS ==="
write_db ${out_prefix}_routed.odb
write_def ${out_prefix}_routed.def

puts "=== DONE ==="
exit

