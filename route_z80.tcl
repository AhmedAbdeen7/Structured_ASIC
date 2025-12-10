#!/usr/bin/env openroad
puts "=========================================="
puts "OpenROAD: z80 Routing (DEF has placement + nets)"
puts "=========================================="

# Tech and cell LEFs
read_lef /OpenROAD-flow-scripts/flow/platforms/sky130hd/lef/sky130_fd_sc_hd.tlef
read_lef /OpenROAD-flow-scripts/flow/platforms/sky130hd/lef/sky130_fd_sc_hd_merged.lef

# Read DEF (already includes nets and placement)
read_def /tmp/z80_placed.def

# Wire RC
set_wire_rc -signal -layer met2
set_wire_rc -clock -layer met5

# Global routing
puts "\nRunning global routing..."
set_routing_layers -signal met1-met5
set_global_routing_layer_adjustment met1-met5 0.5
set_routing_alpha 0.65
global_route -verbose
write_guides /tmp/out/z80_route.guide

# Detailed routing
puts "\nRunning detailed routing..."
detailed_route -output_drc /tmp/out/z80_route.drc \
               -output_maze /tmp/out/z80_route.maze \
               -verbose 1

# Outputs
puts "\nWriting outputs..."
write_db /tmp/out/z80_routed.odb
write_def /tmp/out/z80_routed.def

puts "\nDone!"
exit

