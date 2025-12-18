#!/usr/bin/env openroad
# Add nets to DEF by reading Verilog connectivity

puts "Adding nets to DEF..."

# Read LEFs first
read_lef /OpenROAD-flow-scripts/flow/platforms/sky130hd/lef/sky130_fd_sc_hd.tlef
read_lef /OpenROAD-flow-scripts/flow/platforms/sky130hd/lef/sky130_fd_sc_hd_merged.lef

# Read Verilog and link design FIRST to establish connectivity
read_verilog /tmp/6502.v
link_design top_6502

# Now read DEF to get placement - this will merge with the netlist
read_def -order_wires /tmp/6502_placed.def

# Write DEF with both placement and nets
write_def /tmp/6502_with_nets.def

puts "Done! Check net count..."
exit
