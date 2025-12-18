#!/usr/bin/env python3
"""
Phase 4: DEF File Generator

Generates build/[design_name]/[design_name]_fixed.def containing:
- DIEAREA (from pins.yaml)
- PINS (+ FIXED) from pins.yaml
- COMPONENTS from fabric_cells.yaml (both used and unused) as + FIXED

Usage: python make_def.py <design_name>
Example: python make_def.py 6502
"""

import sys
import os
import json
import yaml
import re
from pathlib import Path
from typing import Dict, List, Tuple, Any, Optional

# Setup paths to import from parent directory
parent_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, parent_dir)

from fabric_parser import (
    parse_fabric_cells,
    parse_fabric_metadata,
    build_template_to_celltype_map
)


def load_yaml(file_path: Path) -> Dict[str, Any]:
    """Load a YAML file"""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            return yaml.safe_load(f)
    except FileNotFoundError:
        print(f"Error: Can't find {file_path}", file=sys.stderr)
        sys.exit(1)
    except yaml.YAMLError as e:
        print(f"Error: Problem reading {file_path}: {e}", file=sys.stderr)
        sys.exit(1)


def snap_to_track(value_um: float, start_um: float, pitch_um: float) -> float:
    """Snap a value to the nearest routing track position.
    
    Args:
        value_um: Original position in microns
        start_um: Track grid start offset in microns
        pitch_um: Track pitch (spacing) in microns
    
    Returns:
        Snapped position in microns
    """
    if pitch_um == 0:
        return value_um
    idx = round((value_um - start_um) / pitch_um)
    return round(start_um + idx * pitch_um, 4)


def load_placement_map(map_file: Path) -> set:
    """Load placement map to determine which cells are used"""
    if not map_file.exists():
        print(f"Warning: Placement map not found: {map_file}", file=sys.stderr)
        return set()
    
    with open(map_file, 'r') as f:
        data = json.load(f)
    
    # Extract placement dict
    if 'placement' in data:
        placement = data['placement']
    else:
        placement = data
    
    # Build set of used slot names
    used_slots = set()
    for cell_name, place_info in placement.items():
        if isinstance(place_info, dict):
            slot_name = place_info.get('slot_name', cell_name)
            used_slots.add(slot_name)
        else:
            used_slots.add(cell_name)
    
    return used_slots


def parse_verilog_instances(verilog_file: Path) -> set:
    """Parse Verilog file and extract all instance names"""
    import re
    
    if not verilog_file.exists():
        print(f"Warning: Verilog file not found: {verilog_file}", file=sys.stderr)
        return set()
    
    instances = set()
    
    # Pattern to match cell instantiation: cell_type instance_name (
    # Examples:
    #   sky130_fd_sc_hd__nand2_2 T0Y0__R0_NAND_0 (
    #   sky130_fd_sc_hd__clkinv_2 T18Y1__R2_INV_0 (
    inst_pattern = re.compile(r'^\s*(sky130_fd_sc_hd__\w+)\s+(\w+)\s*\(', re.MULTILINE)
    
    with open(verilog_file, 'r') as f:
        content = f.read()
    
    for match in inst_pattern.finditer(content):
        instance_name = match.group(2)
        instances.add(instance_name)
    
    return instances


def parse_verilog_ports(verilog_file: Path) -> set:
    """Parse Verilog file and extract all port names from module declaration"""
    import re
    
    if not verilog_file.exists():
        print(f"Warning: Verilog file not found: {verilog_file}", file=sys.stderr)
        return set()
    
    ports = set()
    
    with open(verilog_file, 'r') as f:
        content = f.read()
    
    # Find module declaration: module name ( port1, port2, ... );
    module_pattern = r'module\s+\w+\s*\((.*?)\)\s*;'
    match = re.search(module_pattern, content, re.DOTALL)
    if match:
        port_list = match.group(1)
        # Extract port names (skip direction keywords: input, output)
        port_pattern = r'(?:input|output|inout)\s+(?:\[[^\]]+\]\s+)?(\w+)'
        for port_match in re.finditer(port_pattern, port_list):
            port_name = port_match.group(1)
            ports.add(port_name)
    
    return ports


def parse_verilog_nets(verilog_file: Path) -> Dict[str, List[Tuple[str, str]]]:
    """
    Parse Verilog file and extract net connectivity.
    
    Returns:
        Dict[net_name, List[(instance_name, pin_name)]]
        Each net maps to a list of (instance, pin) tuples connected to it
    """
    import re
    
    if not verilog_file.exists():
        print(f"Warning: Verilog file not found: {verilog_file}", file=sys.stderr)
        return {}
    
    with open(verilog_file, 'r') as f:
        content = f.read()
    
    nets = {}  # {net_name: [(instance, pin), ...]}
    
    # Pattern to match instance declarations:
    # cell_type instance_name ( .pin1(net1), .pin2(net2), ... );
    inst_pattern = r'(sky130_fd_sc_hd__\w+)\s+(\w+)\s*\((.*?)\)\s*;'
    
    for match in re.finditer(inst_pattern, content, re.DOTALL):
        cell_type = match.group(1)
        instance_name = match.group(2)
        connections = match.group(3)
        
        # Parse pin connections: .PIN(NET)
        pin_pattern = r'\.(\w+)\s*\(\s*(\w+)\s*\)'
        for pin_match in re.finditer(pin_pattern, connections):
            pin_name = pin_match.group(1)
            net_name = pin_match.group(2)
            
            if net_name not in nets:
                nets[net_name] = []
            nets[net_name].append((instance_name, pin_name))
    
    # Also parse top-level port assignments: assign output = net;
    # And: input port connects to a net directly
    # For simplicity, assume port name == net name for top-level connections
    
    return nets


def get_cell_dimensions(cell_type: str, cell_definitions: Dict[str, Any],
                        site_width_um: float, site_height_um: float) -> Tuple[float, float]:
    """Get cell width and height in microns"""
    cell_def = cell_definitions.get(cell_type, {})
    width_sites = cell_def.get('width_sites', 1)
    width_um = width_sites * site_width_um
    height_um = site_height_um
    return width_um, height_um


def get_orientation_from_row(row_y_sites: int) -> str:
    """
    Determine DEF orientation based on row.
    Row 0, 2, 4... (even): N (North)
    Row 1, 3, 5... (odd): FS (Flipped South - DEF equivalent of MX)
    """
    if row_y_sites % 2 == 0:
        return 'N'
    else:
        return 'FS'


def generate_def_file(design_name: str, output_file: Path,
                      fabric_metadata: Dict[str, Any],
                      fabric_cells_data: Dict[str, Any],
                      pins_data: Dict[str, Any],
                      used_slots: set,
                      verilog_ports: set,
                      verilog_file: Path = None):
    """Generate DEF file with components and nets"""
    
    # Get units and dimensions
    fabric_info = fabric_metadata.get('fabric_info', {})
    dbu_per_micron = fabric_info.get('units', {}).get('database_units_per_micron', 1000)
    site_dims = fabric_info.get('site_dimensions_um', {})
    site_width_um = site_dims.get('width', 0.46)
    site_height_um = site_dims.get('height', 2.72)
    cell_definitions = fabric_metadata.get('cell_definitions', {})
    
    # Get die dimensions from pins.yaml
    die_info = pins_data.get('pin_placement', {}).get('die', {})
    die_width_um = die_info.get('width_um', 1003.6)
    die_height_um = die_info.get('height_um', 989.2)
    
    # Convert to database units
    die_width_dbu = int(die_width_um * dbu_per_micron)
    die_height_dbu = int(die_height_um * dbu_per_micron)
    
    # Parse fabric cells
    fabric_cells = parse_fabric_cells(fabric_cells_data, fabric_metadata)
    
    # Build template to cell_type map
    tile_definition = fabric_metadata.get('tile_definition', {})
    template_map = build_template_to_celltype_map(tile_definition)
    
    # Handle nested structure
    if 'fabric_cells_by_tile' in fabric_cells_data:
        tiles_data = fabric_cells_data['fabric_cells_by_tile'].get('tiles', {})
    else:
        tiles_data = fabric_cells_data.get('tiles', {})
    
    # Collect all cells from fabric
    all_cells = []
    for tile_name, tile_data in tiles_data.items():
        tile_x_um = float(tile_data.get('x', 0))
        tile_y_um = float(tile_data.get('y', 0))
        
        for cell in tile_data.get('cells', []):
            cell_name = cell.get('name', '')
            
            # Extract template name
            if '__' in cell_name:
                template_name = cell_name.split('__', 1)[1]
            else:
                template_name = cell_name
            
            # Get cell type
            cell_type = template_map.get(template_name, '')
            if not cell_type:
                # Try to infer from template name
                if 'NAND' in template_name:
                    cell_type = 'sky130_fd_sc_hd__nand2_2'
                elif 'OR' in template_name:
                    cell_type = 'sky130_fd_sc_hd__or2_2'
                elif 'AND' in template_name:
                    cell_type = 'sky130_fd_sc_hd__and2_2'
                elif 'INV' in template_name:
                    cell_type = 'sky130_fd_sc_hd__clkinv_2'
                elif 'BUF' in template_name:
                    cell_type = 'sky130_fd_sc_hd__clkbuf_4'
                elif 'DFBBP' in template_name:
                    cell_type = 'sky130_fd_sc_hd__dfbbp_1'
                elif 'TAP' in template_name:
                    cell_type = 'sky130_fd_sc_hd__tapvpwrvgnd_1'
                elif 'DECAP' in template_name:
                    if 'DECAP_3' in template_name:
                        cell_type = 'sky130_fd_sc_hd__decap_3'
                    else:
                        cell_type = 'sky130_fd_sc_hd__decap_4'
                elif 'CONB' in template_name:
                    cell_type = 'sky130_fd_sc_hd__conb_1'
                elif 'FILL' in template_name:
                    cell_type = 'sky130_fd_sc_hd__fill_1'
                else:
                    cell_type = 'UNKNOWN'
            
            # Get cell position (absolute in microns)
            cell_x_um = float(cell.get('x', 0))
            cell_y_um = float(cell.get('y', 0))
            
            # Get cell dimensions
            width_um, height_um = get_cell_dimensions(cell_type, cell_definitions,
                                                     site_width_um, site_height_um)
            
            # Determine orientation from row (Y position in sites)
            # Row 0, 2, 4... -> N, Row 1, 3, 5... -> MX
            row_y_sites = int(cell_y_um / site_height_um) if site_height_um > 0 else 0
            orientation = get_orientation_from_row(row_y_sites)
            
            # Check if cell is used
            is_used = cell_name in used_slots
            
            all_cells.append({
                'name': cell_name,
                'cell_type': cell_type,
                'x_um': cell_x_um,
                'y_um': cell_y_um,
                'width_um': width_um,
                'height_um': height_um,
                'orientation': orientation,
                'is_used': is_used
            })
    
    # Sort cells by name for consistent output
    all_cells.sort(key=lambda c: c['name'])
    
    # Get pins
    pin_placement = pins_data.get('pin_placement', {})
    pins_list = pin_placement.get('pins', [])
    
    # verilog_ports is already passed as parameter - use it to filter pins
    
    # Write DEF file
    with open(output_file, 'w') as f:
        # Header
        f.write("VERSION 5.8 ;\n")
        f.write('DIVIDERCHAR "/" ;\n')
        f.write('BUSBITCHARS "[]" ;\n')
        # If design name starts with a number, prefix with "top_" to match Verilog module name
        def_design_name = design_name
        if def_design_name and def_design_name[0].isdigit():
            def_design_name = f"top_{def_design_name}"
        f.write(f"DESIGN {def_design_name} ;\n")
        f.write(f"UNITS DISTANCE MICRONS {dbu_per_micron} ;\n\n")
        
        # DIEAREA
        f.write(f"DIEAREA ( 0 0 ) ( {die_width_dbu} {die_height_dbu} ) ;\n\n")
        
        # TRACKS section - defines routing grid for each metal layer
        # Sky130 track pitches (in nm): li1=460, met1=340, met2=460, met3=680, met4=920, met5=3400
        # Format: TRACKS { X | Y } start DO numtracks STEP space [ LAYER layerName ] ;
        track_defs = [
            ('li1', 230, 460),    # local interconnect
            ('met1', 170, 340),   # offset 170nm, pitch 340nm
            ('met2', 230, 460),   # offset 230nm, pitch 460nm  
            ('met3', 340, 680),   # offset 340nm, pitch 680nm
            ('met4', 460, 920),   # offset 460nm, pitch 920nm
            ('met5', 1700, 3400), # offset 1700nm, pitch 3400nm
        ]
        
        for layer, offset_nm, pitch_nm in track_defs:
            # Convert to database units (nm to dbu, 1000 dbu per micron = 1 dbu per nm)
            offset_dbu = offset_nm
            pitch_dbu = pitch_nm
            
            # Calculate number of tracks
            num_x_tracks = (die_width_dbu - offset_dbu) // pitch_dbu
            num_y_tracks = (die_height_dbu - offset_dbu) // pitch_dbu
            
            # X direction tracks (vertical wires)
            f.write(f"TRACKS X {offset_dbu} DO {num_x_tracks} STEP {pitch_dbu} LAYER {layer} ;\n")
            # Y direction tracks (horizontal wires)
            f.write(f"TRACKS Y {offset_dbu} DO {num_y_tracks} STEP {pitch_dbu} LAYER {layer} ;\n")
        
        f.write("\n")
        
        # ROW definitions - required for OpenROAD placement validation
        # Site: unithd (defined in sky130hd tech LEF)
        # Site dimensions: 0.46um wide x 2.72um tall
        site_name = "unithd"
        site_width_dbu = 460   # 0.46um in DBU
        site_height_dbu = 2720 # 2.72um in DBU
        
        # Rows start at core origin (with margin)
        row_start_x = 5000  # 5um margin
        row_start_y = 5000  # 5um margin
        
        # Calculate number of sites and rows that fit in core area
        core_width = die_width_dbu - 2 * row_start_x
        core_height = die_height_dbu - 2 * row_start_y
        num_sites_per_row = core_width // site_width_dbu
        num_rows = core_height // site_height_dbu
        
        for row_idx in range(num_rows):
            row_y = row_start_y + row_idx * site_height_dbu
            # Alternate orientation: N for even rows, FS for odd rows
            row_orient = "N" if row_idx % 2 == 0 else "FS"
            f.write(f"ROW ROW_{row_idx} {site_name} {row_start_x} {row_y} {row_orient} DO {num_sites_per_row} BY 1 STEP {site_width_dbu} 0 ;\n")
        
        f.write("\n")
        
        # PINS section - Include ALL pins from pins.yaml
        # In a Structured ASIC, all pins are physical and should be in the DEF
        # even if they're not connected in this particular design
        print(f"  Including all {len(pins_list)} pins")
        
        # Track grid definitions for snapping
        met2_start, met2_pitch = 0.23, 0.46  # met2 vertical tracks
        met3_start, met3_pitch = 0.34, 0.68  # met3 horizontal tracks
        
        # Safe pin half-size (must fit on track and avoid DRC)
        # Use ~0.35 of pitch for half-size, rounded to 5 DBU manufacturing grid
        half_size_dbu = int(round((met2_pitch * dbu_per_micron * 0.35) / 5.0) * 5)
        half_size_dbu = max(half_size_dbu, 70)  # minimum ~0.14um 
        
        f.write(f"PINS {len(pins_list)} ;\n")
        for pin in pins_list:
            pin_name = pin.get('name', '')
            layer = pin.get('layer', 'met2')
            x_um = pin.get('x_um', 0.0)
            y_um = pin.get('y_um', 0.0)
            direction = pin.get('direction', 'INPUT')
            side = pin.get('side', 'south')
            
            # Snap pins to routing track grid and nudge off die boundary
            if layer == 'met2':
                # Snap X to met2 vertical grid
                x_um = snap_to_track(x_um, met2_start, met2_pitch)
                # Nudge Y off die boundary
                if y_um == 0.0:  # South
                    y_um = met2_start
                elif y_um >= die_height_um - 0.1:  # North
                    y_um = snap_to_track(die_height_um - met2_start, met2_start, met2_pitch)
                # Keep Y aligned
                y_um = snap_to_track(y_um, met2_start, met2_pitch)
            elif layer == 'met3':
                # Snap Y to met3 horizontal grid
                y_um = snap_to_track(y_um, met3_start, met3_pitch)
                # Nudge X off die boundary and align to met2 grid
                if x_um <= 0.1:  # West
                    x_um = snap_to_track(0.5, met2_start, met2_pitch)
                    if x_um < 0.5:
                        x_um = round(x_um + met2_pitch, 4)
                elif x_um >= die_width_um - 0.1:  # East
                    x_um = snap_to_track(die_width_um - 0.5, met2_start, met2_pitch)
                    if x_um > die_width_um - 0.5:
                        x_um = round(x_um - met2_pitch, 4)
                else:
                    x_um = snap_to_track(x_um, met2_start, met2_pitch)
            
            # Convert to DBU
            x_dbu = int(x_um * dbu_per_micron)
            y_dbu = int(y_um * dbu_per_micron)
            
            # Write pin with PORT format (required by OpenROAD)
            f.write(f"  - {pin_name} + NET {pin_name}\n")
            f.write(f"    + DIRECTION {direction}\n")
            f.write(f"    + USE SIGNAL\n")
            f.write(f"    + PORT\n")
            f.write(f"      + LAYER {layer} ( -{half_size_dbu} -{half_size_dbu} ) ( {half_size_dbu} {half_size_dbu} )\n")
            f.write(f"      + FIXED ( {x_dbu} {y_dbu} ) N\n")
            f.write(f"    ;\n")
        
        f.write("END PINS\n\n")
        
        # COMPONENTS section - Include ALL fabric cells (used and unused)
        # For Structured ASIC, all cells are physically present and must be in DEF
        # The Verilog only contains used cells, but DEF needs all cells for physical layout
        
        # Build used_cells list for net filtering (nets only reference used cells)
        used_cells = [c for c in all_cells if c['name'] in used_slots]
        
        f.write(f"COMPONENTS {len(all_cells)} ;\n")
        for cell in all_cells:
            cell_name = cell['name']
            cell_type = cell['cell_type']
            x_dbu = int(cell['x_um'] * dbu_per_micron)
            y_dbu = int(cell['y_um'] * dbu_per_micron)
            orientation = cell['orientation']
            
            # CRITICAL: Snap to site grid for OpenROAD detailed routing
            # Site grid for sky130hd unithd: 0.46um (460 DBU) x 2.72um (2720 DBU)
            site_width_dbu = 460
            site_height_dbu = 2720
            x_dbu = round(x_dbu / site_width_dbu) * site_width_dbu
            y_dbu = round(y_dbu / site_height_dbu) * site_height_dbu
            
            # Format: - comp_name cell_type + FIXED ( x y ) orient ;
            f.write(f"  - {cell_name} {cell_type} + FIXED ( {x_dbu} {y_dbu} ) {orientation} ;\n")
        
        f.write("END COMPONENTS\n\n")
        
        # Report cell counts
        print(f"  Total fabric cells: {len(all_cells)}")
        print(f"  Used by design: {len(used_cells)}")
        print(f"  Unused (infrastructure/available): {len(all_cells) - len(used_cells)}")
        
        # NETS section - parse connectivity from Verilog
        print(f"\n=== Generating NETS section ===")
        if verilog_file is None or not verilog_file.exists():
            print(f"  Warning: Verilog file not provided, skipping NETS section")
            f.write(f"END DESIGN\n")
            return
        
        nets_dict = parse_verilog_nets(verilog_file)
        
        # Filter nets to only include those connected to placed instances
        placed_instances = set(c['name'] for c in used_cells)
        valid_nets = {}
        for net_name, connections in nets_dict.items():
            # Keep net if at least one connection is to a placed instance
            valid_connections = [(inst, pin) for inst, pin in connections if inst in placed_instances or inst == 'PORT']
            if len(valid_connections) >= 1:  # At least 1 connection
                valid_nets[net_name] = valid_connections
        
        f.write(f"NETS {len(valid_nets)} ;\n")
        for net_name, connections in sorted(valid_nets.items()):
            f.write(f"  - {net_name}\n")
            for inst, pin in connections:
                if inst == 'PORT':
                    # Top-level port connection
                    f.write(f"    ( PIN {pin} )\n")
                else:
                    # Instance pin connection
                    f.write(f"    ( {inst} {pin} )\n")
            f.write(f"  ;\n")
        f.write("END NETS\n\n")
        
        print(f"  Generated {len(valid_nets)} nets")
        
        # End of file
        f.write(f"END DESIGN\n")
    
    print(f"Generated DEF file: {output_file}")
    print(f"  Die area: {die_width_um:.2f} x {die_height_um:.2f} um")
    print(f"  Pins: {len(pins_list)}")
    print(f"  Components: {len(all_cells)} (ALL fabric cells, FIXED)")
    print(f"  Nets: {len(valid_nets) if verilog_file and verilog_file.exists() else 0}")
    
    # Generate _fp.tcl floorplan initialization file (required by route.tcl)
    fp_tcl_file = str(output_file).replace('.def', '_fp.tcl')
    print(f"\n=== Generating Floorplan TCL ===")
    with open(fp_tcl_file, 'w') as f:
        f.write("# Floorplan Initialization Script\n")
        f.write("# Auto-generated by make_def.py\n")
        f.write(f"catch {{link_design {design_name}}}\n")
        f.write(f"initialize_floorplan -site unithd -die_area \"0 0 {die_width_um} {die_height_um}\" -core_area \"0 0 {die_width_um} {die_height_um}\"\n")
        f.write(f"puts {{\\[Floorplan\\] Die/Core Area set via initialize_floorplan: 0 0 {die_width_um} {die_height_um}}}\n")
    print(f"  Generated: {fp_tcl_file}")


def main():
    if len(sys.argv) < 2:
        print("Usage: python make_def.py <design_name>")
        print("Example: python make_def.py 6502")
        sys.exit(1)
    
    design_name = sys.argv[1]
    
    print("="*80)
    print(f"DEF FILE GENERATOR")
    print(f"Design: {design_name}")
    print("="*80)
    
    # Setup file paths
    fabric_dir = Path('fabric')
    fabric_path = fabric_dir / 'fabric.yaml'
    fabric_cells_path = fabric_dir / 'fabric_cells.yaml'
    pins_path = fabric_dir / 'pins.yaml'
    build_dir = Path('build') / design_name
    placement_map_file = build_dir / f'{design_name}.map'
    
    # Check files
    missing_files = []
    for path, desc in [
        (fabric_path, "Fabric metadata"),
        (fabric_cells_path, "Fabric cells"),
        (pins_path, "Pins"),
    ]:
        if not path.exists():
            missing_files.append((path, desc))
    
    if missing_files:
        print("Error: Missing required files:")
        for path, desc in missing_files:
            print(f"  - {desc}: {path}")
        sys.exit(1)
    
    # Load data
    print("\nLoading data...")
    print("  Loading fabric metadata...")
    fabric_metadata = load_yaml(fabric_path)
    print("  Loading fabric cells (this may take a minute due to large file size)...")
    fabric_cells_data = load_yaml(fabric_cells_path)
    print("  Loading pins...")
    pins_data = load_yaml(pins_path)
    
    # IMPORTANT: Parse the Verilog file to get actual instances
    # This ensures DEF only contains cells that are in the netlist
    verilog_file = build_dir / f'{design_name}_renamed.v'
    if not verilog_file.exists():
        verilog_file = build_dir / f'{design_name}_final.v'
    
    print(f"  Loading Verilog instances and ports from {verilog_file.name}...")
    verilog_instances = parse_verilog_instances(verilog_file)
    verilog_ports = parse_verilog_ports(verilog_file)
    
    # Use Verilog instances as the authoritative list of used cells
    used_slots = verilog_instances
    
    print(f"  [OK] Loaded fabric metadata")
    print(f"  [OK] Loaded fabric cells")
    print(f"  [OK] Loaded pins")
    print(f"  [OK] Found {len(used_slots)} instances in Verilog")
    print(f"  [OK] Found {len(verilog_ports)} ports in Verilog")
    
    # Generate DEF file
    print("\n=== Generating DEF file ===")
    build_dir.mkdir(parents=True, exist_ok=True)
    output_file = build_dir / f'{design_name}_fixed.def'
    
    generate_def_file(
        design_name,
        output_file,
        fabric_metadata,
        fabric_cells_data,
        pins_data,
        used_slots,
        verilog_ports,
        verilog_file
    )
    
    print("\n" + "="*80)
    print("DEF GENERATION COMPLETE")
    print("="*80)
    print(f"  Output: {output_file}")
    print("="*80)


if __name__ == '__main__':
    main()

