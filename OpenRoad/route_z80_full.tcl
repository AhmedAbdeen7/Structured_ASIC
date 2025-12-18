#!/usr/bin/env openroad
# Full routing script for z80 (or any design with DEF+nets).
# Reads DEF with placement+nets, runs global route, then detailed route.

puts "=========================================="
puts "OpenROAD: z80 full routing"
puts "=========================================="

# Tech LEFs
read_lef /OpenROAD-flow-scripts/flow/platforms/sky130hd/lef/sky130_fd_sc_hd.tlef
read_lef /OpenROAD-flow-scripts/flow/platforms/sky130hd/lef/sky130_fd_sc_hd_merged.lef

# Input DEF (already contains placement + nets)
set def_file /tmp/z80_placed.def
puts "Reading DEF: $def_file"
read_def $def_file

# Wire RC
puts "Setting wire RC..."
set_wire_rc -signal -layer met2
set_wire_rc -clock -layer met5

# Global routing
puts "=== GLOBAL ROUTING ==="
set_routing_layers -signal met1-met5
set_global_routing_layer_adjustment met1-met5 0.5
set_routing_alpha 0.65
global_route -verbose -allow_congestion
# Optional: write guides
write_guides /tmp/out/z80.guide
puts "Global routing finished."

# Detailed routing
puts "=== DETAILED ROUTING ==="
# This OpenROAD build may not accept -guide; use guides if supported
detailed_route \
    -output_drc /tmp/out/z80_route.drc \
    -output_maze /tmp/out/z80_route.maze \
    -verbose 1
puts "Detailed routing finished."

# Outputs
puts "Writing outputs..."
write_db /tmp/out/z80_routed.odb
write_def /tmp/out/z80_routed.def

puts "Done!"
exit

