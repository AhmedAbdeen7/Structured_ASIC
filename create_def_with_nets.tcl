#!/usr/bin/env openroad
# Create DEF with new placement + nets from Verilog

puts "Creating DEF with placement and nets..."

# Read LEFs
read_lef /OpenROAD-flow-scripts/flow/platforms/sky130hd/lef/sky130_fd_sc_hd.tlef
read_lef /OpenROAD-flow-scripts/flow/platforms/sky130hd/lef/sky130_fd_sc_hd_merged.lef

# Read Verilog to get netlist
read_verilog /tmp/6502.v

# Read DEF to get NEW placement positions (will add to design)
read_def /tmp/6502_placed.def

# Write combined DEF (has both new positions and nets from Verilog)
write_def /tmp/6502_with_nets.def

puts "Done! DEF with placement + nets written."
exit

