# Commands to run in OpenROAD GUI Tcl console to generate heatmaps
# Copy and paste these into the console at the bottom of the GUI

# 1. Load the 6502 routed design (if not already loaded)
read_db /tmp/out/top_6502_routed.odb

# 2. Generate routing congestion heatmap
gui::heat_map -congestion

# OR try:
# gui::heat_map routing

# 3. For power/IR drop heatmap:
# gui::heat_map -power

# 4. To adjust the color scale:
# gui::heat_map -congestion -scale 0.5

# 5. To turn off heatmap:
# gui::heat_map -clear

# Alternative commands to try:
# report_congestion (this generates text report)
# 
# For IR drop analysis:
# analyze_power_grid -vsrc Vsrc_6502.loc -net VDD
# gui::heat_map -power

