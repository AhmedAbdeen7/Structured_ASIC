#!/usr/bin/env openroad
puts "=========================================="
puts "OpenROAD: 6502 T=500k SA Routing"
puts "=========================================="

# Read LEFs
read_lef /OpenROAD-flow-scripts/flow/platforms/sky130hd/lef/sky130_fd_sc_hd.tlef
read_lef /OpenROAD-flow-scripts/flow/platforms/sky130hd/lef/sky130_fd_sc_hd_merged.lef

# Read Verilog for connectivity
puts "Reading Verilog..."
read_verilog /tmp/6502.v

# Read Liberty for timing
read_liberty /OpenROAD-flow-scripts/flow/platforms/sky130hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib

# Link design to create netlist
link_design top_6502

# Initialize floorplan with site
initialize_floorplan -die_area "0 0 1000000 1000000" \
                     -core_area "0 0 1000000 1000000" \
                     -site unithd

# Read DEF to override with actual placement
puts "Reading placement from DEF..."
read_def /tmp/6502_placed.def -incremental

puts "Setting wire RC..."
set_wire_rc -signal -layer met2
set_wire_rc -clock -layer met5

puts "Running global routing..."
set_routing_layers -signal met1-met5
set_global_routing_layer_adjustment met1-met5 0.5
set_routing_alpha 0.65
global_route -verbose
write_guides /tmp/out/6502_t500k_route.guide

puts "Running detailed routing..."
detailed_route -output_drc /tmp/out/6502_t500k_route.drc \
               -output_maze /tmp/out/6502_t500k_route.maze \
               -verbose 1

puts "Writing outputs..."
write_db /tmp/out/6502_routed_t500k.odb
write_def /tmp/out/6502_routed_t500k.def

puts "Done!"
exit

