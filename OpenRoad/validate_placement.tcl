#!/usr/bin/env openroad
# Validate placement only - no routing

set design_name $::env(DESIGN_NAME)

puts "================================================================================"
puts "Placement Validation Script"
puts "Design: $design_name"
puts "================================================================================"

# Read LEF files
puts "\n=== Reading LEF Files ==="
read_lef $::env(TECH_LEF_FILE)
read_lef $::env(LEF_FILE)
puts "  LEF files read"

# Read Liberty
read_liberty $::env(LIB_FILE)
puts "  Liberty file read"

# Read DEF with placements
puts "\n=== Reading DEF ==="
read_def $::env(DEF_FILE)
puts "  DEF read"

# Check placement
puts "\n=== Placement Statistics ==="
set db [ord::get_db]
set chip [$db getChip]
set block [$chip getBlock]

set total_insts 0
set placed_insts 0
set firm_insts 0
set fixed_insts 0

foreach inst [$block getInsts] {
    incr total_insts
    set status [$inst getPlacementStatus]
    if {$status == "PLACED" || $status == "FIRM" || $status == "LOCKED"} {
        incr placed_insts
    }
    if {$status == "FIRM"} {
        incr firm_insts
    }
    if {$status == "LOCKED"} {
        incr fixed_insts
    }
}

puts "  Total instances: $total_insts"
puts "  Placed instances: $placed_insts"
puts "  FIRM instances: $firm_insts"
puts "  LOCKED instances: $fixed_insts"

if {$placed_insts == $total_insts} {
    puts "  ✓ All instances are placed!"
} else {
    set unplaced [expr {$total_insts - $placed_insts}]
    puts "  ✗ WARNING: $unplaced instances are unplaced"
}

# Check for overlaps
puts "\n=== Checking for Overlaps ==="
if {[catch {check_placement -verbose} err]} {
    puts "  Placement check: $err"
} else {
    puts "  ✓ No placement violations detected"
}

# List nets and pins
puts "\n=== Connectivity Statistics ==="
set nets [$block getNets]
set pins [$block getBTerms]
puts "  Total nets: [llength $nets]"
puts "  Total I/O pins: [llength $pins]"

# Sample a few instances to show their placement
puts "\n=== Sample Instance Placements ==="
set count 0
foreach inst [$block getInsts] {
    if {$count >= 5} break
    set name [$inst getName]
    set status [$inst getPlacementStatus]
    set bbox [$inst getBBox]
    if {$bbox != "NULL"} {
        set x [$bbox xMin]
        set y [$bbox yMin]
        puts "  $name: ($x, $y) - Status: $status"
    }
    incr count
}

puts "\n================================================================================"
puts "Placement Validation Complete"
puts "================================================================================"

