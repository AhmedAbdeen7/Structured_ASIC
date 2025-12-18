#!/usr/bin/env openroad
puts "=========================================="
puts "OpenROAD: 6502 Aggressive SA Routing"
puts "=========================================="

read_lef /OpenROAD-flow-scripts/flow/platforms/sky130hd/lef/sky130_fd_sc_hd.tlef
read_lef /OpenROAD-flow-scripts/flow/platforms/sky130hd/lef/sky130_fd_sc_hd_merged.lef
read_def /tmp/6502_placed.def

puts "Setting wire RC..."
set_wire_rc -signal -layer met2
set_wire_rc -clock -layer met5

puts "Running global routing..."
set_routing_layers -signal met1-met5
set_global_routing_layer_adjustment met1-met5 0.5
set_routing_alpha 0.65
global_route -verbose -allow_congestion
write_guides /tmp/out/6502_route_aggressive.guide

puts "Running detailed routing..."
detailed_route -output_drc /tmp/out/6502_route_aggressive.drc \
               -output_maze /tmp/out/6502_route_aggressive.maze \
               -verbose 1

puts "Writing outputs..."
write_db /tmp/out/6502_routed_aggressive.odb
write_def /tmp/out/6502_routed_aggressive.def

puts "Done!"
exit
