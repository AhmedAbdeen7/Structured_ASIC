#!/usr/bin/env openroad
# Generic routing script (relaxed congestion) for any design with DEF+nets.
# Usage:
#   export DESIGN=<design>
#   cp <design>_fixed.def to /tmp/${DESIGN}_placed.def
#   openroad route_generic_relaxed.tcl

if {![info exists env(DESIGN)]} {
  puts "ERROR: env(DESIGN) not set"
  exit 1
}
set design $env(DESIGN)
set def_file /tmp/${design}_placed.def
set out_prefix /tmp/out/${design}

puts "=========================================="
puts "Routing design (relaxed): $design"
puts "DEF: $def_file"
puts "Outputs: ${out_prefix}_routed.def / .odb"
puts "=========================================="

# LEFs
read_lef /OpenROAD-flow-scripts/flow/platforms/sky130hd/lef/sky130_fd_sc_hd.tlef
read_lef /OpenROAD-flow-scripts/flow/platforms/sky130hd/lef/sky130_fd_sc_hd_merged.lef

# DEF with placement + nets
read_def $def_file

# Wire RC
set_wire_rc -signal -layer met2
set_wire_rc -clock -layer met5

# Global routing (more capacity on lower metals)
puts "=== GLOBAL ROUTING (relaxed) ==="
set_routing_layers -signal met1-met5
set_global_routing_layer_adjustment met1 0.7
set_global_routing_layer_adjustment met2 0.7
set_global_routing_layer_adjustment met3-met5 0.5
set_routing_alpha 0.6
global_route -verbose -allow_congestion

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

