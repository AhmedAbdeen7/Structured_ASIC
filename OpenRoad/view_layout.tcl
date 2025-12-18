#!/usr/bin/env openroad
# View Layout Script - Generate PNG images of routed design

puts "=== Layout Viewer ==="
puts "Reading LEF files..."

read_lef /OpenROAD-flow-scripts/flow/platforms/sky130hd/lef/sky130_fd_sc_hd.tlef
read_lef /OpenROAD-flow-scripts/flow/platforms/sky130hd/lef/sky130_fd_sc_hd_merged.lef

puts "Reading routed DEF..."
read_def top_6502_routed.def

puts "Generating layout images..."
puts "  Full chip view (1200 DPI)..."
save_image -resolution 1200 top_6502_layout_full.png

puts "  Zoomed view (2400 DPI)..."
save_image -resolution 2400 -area {0 0 500000 500000} top_6502_layout_zoom.png

puts "=== Complete ==="
puts "Images saved:"
puts "  - top_6502_layout_full.png"
puts "  - top_6502_layout_zoom.png"

exit

