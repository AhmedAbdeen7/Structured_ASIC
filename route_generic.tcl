#!/usr/bin/env openroad
# Generic routing script for any design that already has a DEF with nets.
# Usage:
#   export DESIGN=<design>
#   # ensure /tmp/${DESIGN}_placed.def exists (placement + nets)
#   openroad route_generic.tcl

if {![info exists env(DESIGN)]} {
  puts "ERROR: env(DESIGN) not set"
  exit 1
}
set design $env(DESIGN)
set def_file /tmp/${design}_placed.def
set out_prefix /tmp/out/${design}

puts "=========================================="
puts "Routing design: $design"
puts "DEF: $def_file"
puts "Outputs: ${out_prefix}_routed.def / .odb"
puts "=========================================="

# LEFs (technology + merged stdcells)
read_lef /OpenROAD-flow-scripts/flow/platforms/sky130hd/lef/sky130_fd_sc_hd.tlef
read_lef /OpenROAD-flow-scripts/flow/platforms/sky130hd/lef/sky130_fd_sc_hd_merged.lef

# Liberty (timing library) - REQUIRED by Phase 4
set lib_file /OpenROAD-flow-scripts/flow/platforms/sky130hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib
if {[file exists $lib_file]} {
  puts "Reading liberty: $lib_file"
  read_liberty $lib_file
} else {
  puts "WARNING: Liberty file not found: $lib_file"
}

# Read DEF with placement + nets
read_def $def_file

# Verilog (netlist) - REQUIRED by Phase 4
# Note: read_verilog after read_def adds logical connectivity without re-placing cells
set verilog_file /tmp/${design}_renamed.v
if {[file exists $verilog_file]} {
  puts "Reading verilog: $verilog_file"
  read_verilog $verilog_file
}

# Mark clock nets for global routing
puts "\n=== MARKING CLOCK NETS ==="
set db [ord::get_db]
set chip [$db getChip]
set block [$chip getBlock]
set all_nets [$block getNets]
set clock_count 0
foreach net $all_nets {
    set net_name [$net getName]
    set net_name_lower [string tolower $net_name]
    set is_clock 0
    if {[string match "*clk*" $net_name_lower] || [string match "cts_clk_*" $net_name]} {
        set is_clock 1
    }
    if {!$is_clock} {
        set iterms [$net getITerms]
        foreach iterm $iterms {
            set mterm [$iterm getMTerm]
            if {$mterm != "NULL"} {
                set pin_name [$mterm getName]
                if {[string equal -nocase $pin_name "CLK"]} {
                    set is_clock 1
                    break
                }
            }
        }
    }
    if {$is_clock} {
        # Mark net as clock using setSigType
        $net setSigType "CLOCK"
        # Also try to create clock constraint on the net's driver pin
        set iterms [$net getITerms]
        set bterms [$net getBTerms]
        set driver_pin ""
        foreach bterm $bterms {
            if {[$bterm getIoType] == "INPUT"} {
                set driver_pin [get_ports [$bterm getName]]
                break
            }
        }
        if {$driver_pin != ""} {
            if {[catch {create_clock -name clk_${net_name} -period 10.0 $driver_pin} err]} {
                # Ignore errors
            }
        }
        incr clock_count
    }
}
puts "  Created clock constraints for $clock_count nets"
set_propagated_clock [all_clocks]

# Wire RC (simple defaults)
set_wire_rc -signal -layer met2
set_wire_rc -clock -layer met5

# Global routing
puts "=== GLOBAL ROUTING ==="
set_routing_layers -signal li1-met5
set_global_routing_layer_adjustment li1-met5 0.5
set_routing_alpha 0.65
global_route -verbose -allow_congestion
# Optional: write guides if needed by your build
# write_guides ${out_prefix}.guide

# Detailed routing
puts "=== DETAILED ROUTING ==="
detailed_route \
  -output_drc ${out_prefix}_route.drc \
  -output_maze ${out_prefix}_route.maze \
  -verbose 1

# Write outputs FIRST to ensure they're saved even if post-processing fails
puts "=== WRITING OUTPUTS ==="
write_db ${out_prefix}_routed.odb
write_def ${out_prefix}_routed.def
puts "  Outputs written successfully"

# Optional post-processing (skip if causing crashes)
puts "=== POST-PROCESSING (OPTIONAL) ==="
# Skip extract_parasitics - it's causing cleanup crashes in this OpenROAD build
# The routing is complete and outputs are saved, so this is not critical
puts "  Skipping extract_parasitics (causes cleanup crash in this build)"

# Report congestion - Optional (command may not exist)
if {[catch {
  report_congestion -file ${out_prefix}_congestion.rpt
  puts "  Congestion report generated"
} err]} {
  puts "  NOTE: report_congestion not available (congestion info already in routing output above)"
}

puts "=== DONE ==="
# Use exit 0 to ensure clean exit
exit 0

