# Phase 4 Execution Script
# Runs all Phase 4 scripts for a given design

param(
    [Parameter(Mandatory=$true)]
    [string]$DesignName
)

Write-Host "================================================================================"
Write-Host "Running Phase 4 scripts for design: $DesignName"
Write-Host "================================================================================"

# Step 1: Generate DEF file
Write-Host "`n[1/3] Running make_def.py..."
python make_def.py $DesignName
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: make_def.py failed"
    exit 1
}

# Step 2: Rename Verilog instances
Write-Host "`n[2/3] Running rename.py..."
python rename.py $DesignName
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: rename.py failed"
    exit 1
}

# Step 3: Note about routing
Write-Host "`n[3/3] Routing (route.tcl) requires OpenROAD"
Write-Host "To run routing manually:"
Write-Host "  `$env:DESIGN_NAME='$DesignName'"
Write-Host "  openroad route.tcl"

Write-Host "`n================================================================================"
Write-Host "Phase 4 scripts completed for $DesignName"
Write-Host "================================================================================"

