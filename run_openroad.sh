#!/bin/bash
# Helper script to run OpenROAD routing in Docker container
# Usage: ./run_openroad.sh <design_name> [container_name]

DESIGN_NAME=${1:-arith}
CONTAINER_NAME=${2:-dreamy_feistel}

echo "================================================================================"
echo "Running OpenROAD Routing in Docker"
echo "Design: $DESIGN_NAME"
echo "Container: $CONTAINER_NAME"
echo "================================================================================"

# Check if container is running
if ! docker ps --format '{{.Names}}' | grep -q "^${CONTAINER_NAME}$"; then
    echo "Error: Container '$CONTAINER_NAME' is not running"
    echo "Available containers:"
    docker ps --format '{{.Names}}'
    exit 1
fi

# Create working directory in container
echo "Setting up working directory in container..."
docker exec $CONTAINER_NAME bash -c "mkdir -p /tmp/openroad_work"

# Copy files into container
echo "Copying files into container..."
docker cp build/${DESIGN_NAME}/${DESIGN_NAME}_fixed.def ${CONTAINER_NAME}:/tmp/openroad_work/
docker cp build/${DESIGN_NAME}/${DESIGN_NAME}_renamed.v ${CONTAINER_NAME}:/tmp/openroad_work/
docker cp route.tcl ${CONTAINER_NAME}:/tmp/openroad_work/
docker cp tech/sky130_fd_sc_hd.lef ${CONTAINER_NAME}:/tmp/openroad_work/ 2>/dev/null || echo "Warning: LEF file not found, using default"
docker cp fabric/fabric.lib ${CONTAINER_NAME}:/tmp/openroad_work/ 2>/dev/null || echo "Warning: Liberty file not found, using default"

# Find OpenROAD executable in container
echo "Finding OpenROAD executable..."
OPENROAD_PATH=$(docker exec $CONTAINER_NAME bash -c "which openroad 2>/dev/null || find /tools -name openroad -type f 2>/dev/null | head -1 || find /usr -name openroad -type f 2>/dev/null | head -1 || echo ''")

if [ -z "$OPENROAD_PATH" ]; then
    echo "Error: Could not find OpenROAD executable in container"
    echo "Please provide the path to OpenROAD in the container"
    exit 1
fi

echo "Found OpenROAD at: $OPENROAD_PATH"

# Run OpenROAD
echo ""
echo "Running OpenROAD..."
docker exec -w /tmp/openroad_work $CONTAINER_NAME bash -c "
    export DESIGN_NAME=$DESIGN_NAME
    export DEF_FILE=/tmp/openroad_work/${DESIGN_NAME}_fixed.def
    export VERILOG_FILE=/tmp/openroad_work/${DESIGN_NAME}_renamed.v
    export LEF_FILE=/tmp/openroad_work/sky130_fd_sc_hd.lef
    export LIB_FILE=/tmp/openroad_work/fabric.lib
    $OPENROAD_PATH route.tcl
"

# Copy results back
echo ""
echo "Copying results back..."
docker cp ${CONTAINER_NAME}:/tmp/openroad_work/${DESIGN_NAME}_routed.def build/${DESIGN_NAME}/ 2>/dev/null && echo "  ✓ Routed DEF file copied"

echo ""
echo "================================================================================"
echo "Done!"
echo "================================================================================"

