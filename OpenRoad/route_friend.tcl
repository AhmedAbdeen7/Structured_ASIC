# OpenROAD routing script (friend version)

# Usage: openroad -exit route_friend.tcl

# Check required env vars
set required_vars {DESIGN_NAME LEF_FILES LIB_FILES DEF_FILE OUTPUT_DIR}
foreach var $required_vars {
    if {![info exists ::env($var)]} {
        puts "Error: Environment variable $var is not set."
        exit 1
    }
}

puts "[Generic-Route] Reading configuration..."

# Read LEF files
if {[info exists ::env(TECH_LEF)]} {
    if {[file exists $::env(TECH_LEF)]} {
        set temp_tech_lef "build/tech_renamed.lef"
        file mkdir "build"
        file copy -force $::env(TECH_LEF) $temp_tech_lef
        puts "Reading Tech LEF: $temp_tech_lef (renamed from $::env(TECH_LEF))"
        read_lef $temp_tech_lef
    } else {
        puts "Warning: Tech LEF file $::env(TECH_LEF) not found"
    }
}
foreach lef [split $::env(LEF_FILES) " "] {
    if {[file exists $lef]} {
        puts "Reading LEF: $lef"
        read_lef $lef
    } else {
        puts "Warning: LEF file $lef not found"
    }
}

# Read Liberty
foreach lib [split $::env(LIB_FILES) " "] {
    if {[file exists $lib]} {
        read_liberty $lib
    } else {
        puts "Warning: LIB file $lib not found"
    }
}

# Read Verilog (needed for connectivity)
if {[info exists ::env(VERILOG_FILE)]} {
    read_verilog $::env(VERILOG_FILE)
}

# Link design
set design_name $::env(DESIGN_NAME)
link_design $design_name

# Read DEF (apply placement)
read_def -floorplan_initialize $::env(DEF_FILE)

# Explicit tracks
make_tracks li1  -x_offset 0.23 -x_pitch 0.46 -y_offset 0.17 -y_pitch 0.34
make_tracks met1 -x_offset 0.17 -x_pitch 0.34 -y_offset 0.17 -y_pitch 0.34
make_tracks met2 -x_offset 0.23 -x_pitch 0.46 -y_offset 0.23 -y_pitch 0.46
make_tracks met3 -x_offset 0.34 -x_pitch 0.68 -y_offset 0.34 -y_pitch 0.68
make_tracks met4 -x_offset 0.46 -x_pitch 0.92 -y_offset 0.46 -y_pitch 0.92
make_tracks met5 -x_offset 0.80 -x_pitch 1.60 -y_offset 0.80 -y_pitch 1.60

# Global route
puts "[Generic-Route] Starting Global Route..."
if {[info exists ::env(GR_ADJUST)]} {
    set_global_routing_layer_adjustment * $::env(GR_ADJUST)
}
if {[catch {global_route -congestion_iterations 50 -verbose} error_msg]} {
    puts "[Generic-Route] Global Routing failed with error: $error_msg"
    puts "[Generic-Route] Saving partial database for debugging..."
    write_db $::env(OUTPUT_DIR)/${design_name}_failed_route.odb
    exit 1
}

# Detailed route
puts "[Generic-Route] Starting Detailed Route..."
detailed_route -output_drc $::env(OUTPUT_DIR)/${design_name}_drc.rpt \
               -output_maze $::env(OUTPUT_DIR)/${design_name}_maze.log \
               -output_guide $::env(OUTPUT_DIR)/${design_name}.guide

# Congestion report
puts "[Generic-Route] Reporting Congestion..."
report_congestion -histogram > $::env(OUTPUT_DIR)/${design_name}_congestion.rpt

# Save outputs
puts "[Generic-Route] Saving outputs..."
write_def $::env(OUTPUT_DIR)/${design_name}_routed.def
write_db  $::env(OUTPUT_DIR)/${design_name}_routed.odb
puts "[Generic-Route] Completed."

