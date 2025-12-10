# PowerShell script to run OpenROAD in Docker
# Usage: .\run_openroad.ps1 [container_id] [design_name]

param(
    [string]$ContainerId = "f2d563fa7832",
    [string]$DesignName = "arith"
)

Write-Host "================================================================================"
Write-Host "Running OpenROAD in Docker"
Write-Host "Container: $ContainerId"
Write-Host "Design: $DesignName"
Write-Host "================================================================================"

# Check if container exists
$container = docker ps -a --filter "id=$ContainerId" --format "{{.ID}}"
if (-not $container) {
    Write-Host "Error: Container $ContainerId not found"
    exit 1
}

# Start container if not running
Write-Host "`nStarting container..."
docker start $ContainerId | Out-Null
Start-Sleep -Seconds 2

# Copy files
Write-Host "`nCopying files to container..."
docker cp "build\$DesignName\${DesignName}_renamed.v" "${ContainerId}:/tmp/" | Out-Null
Write-Host "  ✓ Verilog file"
docker cp "build\$DesignName\${DesignName}_fixed.def" "${ContainerId}:/tmp/" | Out-Null
Write-Host "  ✓ DEF file"
docker cp "route.tcl" "${ContainerId}:/tmp/" | Out-Null
Write-Host "  ✓ route.tcl"
docker cp "tech\sky130_fd_sc_hd.lef" "${ContainerId}:/tmp/" | Out-Null
Write-Host "  ✓ LEF file"
docker cp "fabric\fabric.lib" "${ContainerId}:/tmp/" | Out-Null
Write-Host "  ✓ Liberty file"

# Run OpenROAD
Write-Host "`nRunning OpenROAD..."
Write-Host "================================================================================"
docker exec -it $ContainerId bash -c @"
cd /tmp
export DESIGN_NAME=$DesignName
export DEF_FILE=/tmp/${DesignName}_fixed.def
export VERILOG_FILE=/tmp/${DesignName}_renamed.v
export LEF_FILE=/tmp/sky130_fd_sc_hd.lef
export LIB_FILE=/tmp/fabric.lib
/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad route.tcl
"@

Write-Host "`n================================================================================"
Write-Host "Done!"
Write-Host "================================================================================"

