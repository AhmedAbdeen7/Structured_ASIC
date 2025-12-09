#!/usr/bin/env python3
"""
Phase 1 Fabric Visualizer - creates a nice PNG of the fabric layout

This generates a professional-looking visualization showing:
- All fabric cells (color-coded by type)
- I/O pins around the edges
- Die and core boundaries
- Scale bars and dimensions
- Legend with cell counts

Usage: python visualize.py
"""

import sys
import yaml
from pathlib import Path
from collections import Counter
from PIL import Image, ImageDraw, ImageFont

# Color palette - picked these to look good together
COLORS = {
    'nand': (255, 107, 107),      # Coral red
    'or': (78, 205, 196),          # Turquoise
    'and': (149, 225, 211),        # Mint
    'inv': (255, 177, 66),         # Orange
    'clkinv': (255, 200, 87),      # Yellow-orange
    'buf': (119, 221, 119),        # Light green
    'clkbuf': (135, 206, 235),     # Sky blue
    'dfbbp': (218, 160, 221),      # Plum
    'dff': (186, 85, 211),         # Purple
    'tap': (211, 211, 211),        # Light gray
    'decap': (192, 192, 192),      # Silver
    'conb': (169, 169, 169),       # Dark gray
    'fill': (245, 245, 245),       # White smoke
}

PIN_COLORS = {
    'INPUT': (52, 152, 219),       # Blue
    'OUTPUT': (231, 76, 60),       # Red
    'INOUT': (46, 204, 113),       # Green
}


def load_yaml(path):
    """Load a YAML file"""
    with open(path, 'r') as f:
        return yaml.safe_load(f)


def get_cell_color(cell_type):
    """Figure out what color a cell should be"""
    cell_lower = cell_type.lower()
    for key, color in COLORS.items():
        if key in cell_lower:
            return color
    return (200, 200, 200)  # Default gray


def load_fabric_data():
    """Load all the fabric data we need"""
    print("Loading fabric data...")
    
    fabric_dir = Path('fabric')
    
    # Load the YAML files
    fabric_meta = load_yaml(fabric_dir / 'fabric.yaml')
    fabric_cells = load_yaml(fabric_dir / 'fabric_cells.yaml')
    pins_data = load_yaml(fabric_dir / 'pins.yaml')
    
    # Get site dimensions
    site_info = fabric_meta.get('fabric_info', {}).get('site_dimensions_um', {})
    site_w = site_info.get('width', 0.46)
    site_h = site_info.get('height', 2.72)
    
    # Get fabric layout
    layout = fabric_meta.get('fabric_layout', {})
    tiles_x = layout.get('tiles_x', 36)
    tiles_y = layout.get('tiles_y', 90)
    
    # Get cell definitions for widths
    cell_defs = fabric_meta.get('cell_definitions', {})
    tile_def = fabric_meta.get('tile_definition', {})
    
    # Calculate die size
    tile_def_dims = tile_def.get('dimensions_sites', {})
    tile_w_sites = tile_def_dims.get('width', 60)
    tile_h_sites = tile_def_dims.get('height', 4)
    
    die_w = tiles_x * tile_w_sites * site_w
    die_h = tiles_y * tile_h_sites * site_h
    
    print(f"  Die: {die_w:.1f} x {die_h:.1f} um")
    print(f"  Tiles: {tiles_x} x {tiles_y}")
    
    return {
        'fabric_meta': fabric_meta,
        'fabric_cells': fabric_cells,
        'pins_data': pins_data,
        'site_w': site_w,
        'site_h': site_h,
        'die_w': die_w,
        'die_h': die_h,
        'tiles_x': tiles_x,
        'tiles_y': tiles_y,
        'cell_defs': cell_defs,
        'tile_def': tile_def,
    }


def build_template_map(tile_def):
    """Map template names to cell types"""
    template_map = {}
    for cell in tile_def.get('cells', []):
        template_map[cell.get('template_name', '')] = cell.get('cell_type', '')
    return template_map


def collect_all_cells(fabric_data):
    """Extract all cells from the fabric with their positions"""
    print("Collecting cells...")
    
    cells_data = fabric_data['fabric_cells']
    
    # Handle nested structure
    if 'fabric_cells_by_tile' in cells_data:
        tiles = cells_data['fabric_cells_by_tile'].get('tiles', {})
    else:
        tiles = cells_data.get('tiles', {})
    
    template_map = build_template_map(fabric_data['tile_def'])
    cell_defs = fabric_data['cell_defs']
    site_w = fabric_data['site_w']
    site_h = fabric_data['site_h']
    
    all_cells = []
    
    for tile_name, tile_data in tiles.items():
        for cell in tile_data.get('cells', []):
            cell_name = cell.get('name', '')
            
            # Extract template name
            if '__' in cell_name:
                template = cell_name.split('__', 1)[1]
            else:
                template = cell_name
            
            # Get cell type
            cell_type = template_map.get(template, '')
            if not cell_type:
                cell_type = infer_cell_type(template)
            
            # Get cell width
            cell_def = cell_defs.get(cell_type, {})
            width_sites = cell_def.get('width_sites', 1)
            width_um = width_sites * site_w
            height_um = site_h
            
            all_cells.append({
                'x': cell.get('x', 0),
                'y': cell.get('y', 0),
                'w': width_um,
                'h': height_um,
                'type': cell_type,
            })
    
    print(f"  Found {len(all_cells):,} cells")
    return all_cells


def infer_cell_type(template_name):
    """Guess cell type from template name"""
    if 'NAND' in template_name:
        return 'sky130_fd_sc_hd__nand2_2'
    elif 'OR' in template_name:
        return 'sky130_fd_sc_hd__or2_2'
    elif 'INV' in template_name:
        return 'sky130_fd_sc_hd__clkinv_2'
    elif 'BUF' in template_name:
        return 'sky130_fd_sc_hd__clkbuf_4'
    elif 'DFBBP' in template_name:
        return 'sky130_fd_sc_hd__dfbbp_1'
    elif 'TAP' in template_name:
        return 'sky130_fd_sc_hd__tapvpwrvgnd_1'
    elif 'DECAP' in template_name:
        return 'sky130_fd_sc_hd__decap_4'
    elif 'CONB' in template_name:
        return 'sky130_fd_sc_hd__conb_1'
    return 'unknown'


def collect_pins(fabric_data):
    """Extract all I/O pins"""
    print("Collecting pins...")
    
    pins_yaml = fabric_data['pins_data']
    pin_placement = pins_yaml.get('pin_placement', {})
    pins_list = pin_placement.get('pins', [])
    
    pins = []
    for p in pins_list:
        pins.append({
            'name': p.get('name', ''),
            'side': p.get('side', ''),
            'x': p.get('x_um', 0),
            'y': p.get('y_um', 0),
            'direction': p.get('direction', 'INPUT'),
        })
    
    print(f"  Found {len(pins)} pins")
    return pins


def create_visualization(fabric_data, cells, pins, output_path):
    """Create the PNG visualization"""
    print("\nGenerating visualization...")
    
    die_w = fabric_data['die_w']
    die_h = fabric_data['die_h']
    
    # Figure out scale - fit to ~8000px wide
    target_width = 8000
    scale = target_width / die_w
    
    # Image dimensions
    img_w = int(die_w * scale)
    img_h = int(die_h * scale)
    
    # Add margins for labels and legend
    margin = 200
    legend_width = 350
    canvas_w = img_w + margin * 2 + legend_width
    canvas_h = img_h + margin * 2
    
    print(f"  Canvas: {canvas_w} x {canvas_h} px")
    print(f"  Scale: {scale:.2f} px/um")
    
    # Create image
    img = Image.new('RGB', (canvas_w, canvas_h), 'white')
    draw = ImageDraw.Draw(img, 'RGBA')
    
    # Try to load a nice font
    try:
        font_big = ImageFont.truetype("arial.ttf", 24)
        font = ImageFont.truetype("arial.ttf", 16)
        font_small = ImageFont.truetype("arial.ttf", 12)
    except:
        font_big = ImageFont.load_default()
        font = ImageFont.load_default()
        font_small = ImageFont.load_default()
    
    # Offset for drawing
    ox = margin
    oy = margin
    
    # Draw title
    draw.text((ox, 20), "Structured ASIC Fabric Layout", font=font_big, fill='black')
    draw.text((ox, 50), f"Die: {die_w:.1f} × {die_h:.1f} μm  |  {len(cells):,} cells  |  {len(pins)} pins", 
              font=font, fill=(80, 80, 80))
    
    # Draw die boundary
    draw.rectangle([ox, oy, ox + img_w, oy + img_h], 
                  outline='black', width=3)
    
    # Draw core area (slightly inside die)
    core_margin = int(5 * scale)
    draw.rectangle([ox + core_margin, oy + core_margin, 
                   ox + img_w - core_margin, oy + img_h - core_margin],
                  outline=(0, 119, 187), width=2)
    
    print("  Drawing cells...")
    # Draw cells
    for cell in cells:
        x = ox + int(cell['x'] * scale)
        y = oy + int(cell['y'] * scale)
        w = max(1, int(cell['w'] * scale))
        h = max(1, int(cell['h'] * scale))
        
        color = get_cell_color(cell['type'])
        # Draw with transparency
        draw.rectangle([x, y, x + w, y + h],
                      fill=color + (128,),  # 50% transparent
                      outline=(100, 100, 100, 180),
                      width=1)
    
    print("  Drawing pins...")
    # Draw pins
    pin_size = int(3 * scale)
    for pin in pins:
        # Position pins at die edges based on side
        side = pin['side'].lower()
        if side == 'north':
            px = ox + int(pin['x'] * scale)
            py = oy
        elif side == 'south':
            px = ox + int(pin['x'] * scale)
            py = oy + img_h
        elif side == 'east':
            px = ox + img_w
            py = oy + int(pin['y'] * scale)
        elif side == 'west':
            px = ox
            py = oy + int(pin['y'] * scale)
        else:
            continue
        
        color = PIN_COLORS.get(pin['direction'], (100, 100, 100))
        draw.ellipse([px - pin_size, py - pin_size, 
                     px + pin_size, py + pin_size],
                    fill=color, outline='black', width=1)
    
    # Draw legend
    legend_x = ox + img_w + margin + 20
    legend_y = oy + 20
    
    draw.text((legend_x, legend_y), "Cell Types", font=font_big, fill='black')
    legend_y += 40
    
    # Count cells by type
    type_counts = Counter()
    for cell in cells:
        short_type = cell['type'].replace('sky130_fd_sc_hd__', '')
        type_counts[short_type] += 1
    
    # Show top cell types
    for cell_type, count in type_counts.most_common(10):
        full_type = f'sky130_fd_sc_hd__{cell_type}'
        color = get_cell_color(full_type)
        
        # Draw color box
        draw.rectangle([legend_x, legend_y, legend_x + 20, legend_y + 14],
                      fill=color, outline='gray')
        
        # Draw label
        draw.text((legend_x + 28, legend_y - 2), 
                 f"{cell_type}: {count:,}", 
                 font=font_small, fill='black')
        legend_y += 22
    
    # Pin legend
    legend_y += 20
    draw.text((legend_x, legend_y), "I/O Pins", font=font, fill='black')
    legend_y += 25
    
    for direction, color in PIN_COLORS.items():
        pin_count = sum(1 for p in pins if p['direction'] == direction)
        if pin_count > 0:
            draw.ellipse([legend_x, legend_y, legend_x + 12, legend_y + 12],
                        fill=color, outline='black')
            draw.text((legend_x + 20, legend_y - 2),
                     f"{direction}: {pin_count}",
                     font=font_small, fill='black')
            legend_y += 20
    
    # Draw scale bar
    scale_bar_um = 100
    scale_bar_px = int(scale_bar_um * scale)
    bar_x = ox
    bar_y = oy + img_h + 30
    
    draw.rectangle([bar_x, bar_y, bar_x + scale_bar_px, bar_y + 8],
                  fill='black')
    draw.text((bar_x, bar_y + 12), f"{scale_bar_um} μm", 
             font=font_small, fill='black')
    
    # Add dimension labels
    dim_y = oy + img_h + 60
    draw.text((ox, dim_y), f"Width: {die_w:.1f} μm ({img_w} px)",
             font=font_small, fill=(100, 100, 100))
    draw.text((ox + 300, dim_y), f"Height: {die_h:.1f} μm ({img_h} px)",
             font=font_small, fill=(100, 100, 100))
    
    # Save
    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path, 'PNG', optimize=True)
    print(f"\n  Saved: {output_path}")
    print(f"  Size: {canvas_w} x {canvas_h} px")


def main():
    print("="*80)
    print("Phase 1 - Fabric Visualization")
    print("="*80)
    
    # Load everything
    fabric_data = load_fabric_data()
    cells = collect_all_cells(fabric_data)
    pins = collect_pins(fabric_data)
    
    # Create the visualization
    output = Path('build/fabric_layout.png')
    create_visualization(fabric_data, cells, pins, output)
    
    print("\n" + "="*80)
    print("Done!")
    print("="*80)


def visualize_cts_tree(design_name: str, output_path: Path):
    """
    Generate CTS tree visualization showing DFFs and clock buffers.
    
    Usage: python visualize.py cts <design_name>
    """
    import json
    
    print("="*80)
    print(f"CTS Tree Visualization: {design_name}")
    print("="*80)
    
    # Load placement map
    build_dir = Path('build') / design_name
    placement_map_file = build_dir / f'{design_name}.map'
    
    if not placement_map_file.exists():
        print(f"Error: Placement map not found: {placement_map_file}")
        print("  Run eco_generator.py first to generate CTS")
        return
    
    with open(placement_map_file, 'r') as f:
        placement_data = json.load(f)
    
    placement = placement_data.get('placement', {})
    cts_buffers = placement_data.get('cts_buffers', [])
    cts_tree = placement_data.get('cts_tree', {})  # Get the actual tree structure
    
    # Load fabric data for dimensions
    fabric_data = load_fabric_data()
    die_w = fabric_data['die_w']
    die_h = fabric_data['die_h']
    
    # Find DFFs
    dffs = []
    dff_dict = {}  # Map DFF name to position for tree traversal
    for cell_name, place_info in placement.items():
        if 'dfbbp' in place_info.get('cell_type', '').lower():
            dff_info = {
                'name': cell_name,
                'x': place_info['x'],
                'y': place_info['y']
            }
            dffs.append(dff_info)
            dff_dict[cell_name] = dff_info
    
    # Find CTS buffers
    buffers = []
    buffer_dict = {}  # Map buffer slot to position
    for buf_slot in cts_buffers:
        # Buffers are stored with "cts_buf_" prefix in placement
        buf_key = f"cts_buf_{buf_slot}"
        if buf_key in placement:
            buf_info = placement[buf_key]
            buf_data = {
                'name': buf_slot,
                'x': buf_info['x'],
                'y': buf_info['y']
            }
            buffers.append(buf_data)
            buffer_dict[buf_slot] = buf_data
        elif buf_slot in placement:
            # Also check direct slot name
            buf_info = placement[buf_slot]
            buf_data = {
                'name': buf_slot,
                'x': buf_info['x'],
                'y': buf_info['y']
            }
            buffers.append(buf_data)
            buffer_dict[buf_slot] = buf_data
    
    print(f"  Found {len(dffs)} DFFs")
    print(f"  Found {len(buffers)} CTS buffers")
    
    # Create visualization
    target_width = 4000
    scale = target_width / die_w
    img_w = int(die_w * scale)
    img_h = int(die_h * scale)
    margin = 100
    canvas_w = img_w + margin * 2
    canvas_h = img_h + margin * 2
    
    img = Image.new('RGB', (canvas_w, canvas_h), 'white')
    draw = ImageDraw.Draw(img, 'RGBA')
    
    try:
        font_big = ImageFont.truetype("arial.ttf", 24)
        font = ImageFont.truetype("arial.ttf", 16)
        font_small = ImageFont.truetype("arial.ttf", 12)
    except:
        font_big = ImageFont.load_default()
        font = ImageFont.load_default()
        font_small = ImageFont.load_default()
    
    ox, oy = margin, margin
    
    # Draw title
    draw.text((ox, 20), f"Clock Tree Synthesis - {design_name}", font=font_big, fill='black')
    draw.text((ox, 50), f"{len(dffs)} DFFs, {len(buffers)} buffers", font=font, fill=(80, 80, 80))
    
    # Draw die boundary
    draw.rectangle([ox, oy, ox + img_w, oy + img_h], outline='black', width=2)
    
    # Draw DFFs (sinks) in purple
    # Note: Fabric coordinates have origin at bottom-left, image has origin at top-left
    # So we need to flip Y: image_y = img_h - fabric_y
    dff_size = int(3 * scale)
    for dff in dffs:
        x = ox + int(dff['x'] * scale)
        y = oy + img_h - int(dff['y'] * scale)  # Flip Y axis
        draw.ellipse([x - dff_size, y - dff_size, x + dff_size, y + dff_size],
                    fill=(186, 85, 211), outline='black', width=1)
    
    # Draw CTS buffers in blue
    buf_size = int(4 * scale)
    for buf in buffers:
        x = ox + int(buf['x'] * scale)
        y = oy + img_h - int(buf['y'] * scale)  # Flip Y axis
        draw.rectangle([x - buf_size, y - buf_size, x + buf_size, y + buf_size],
                      fill=(135, 206, 235), outline='black', width=2)
    
    # Draw connections using the actual tree structure
    def draw_tree_connections(tree_node, parent_pos=None):
        """Recursively draw tree connections"""
        if tree_node is None:
            return
        
        if tree_node.get('type') == 'buffer':
            buf_slot = tree_node['buffer_slot']
            if buf_slot in buffer_dict:
                buf = buffer_dict[buf_slot]
                buf_x = ox + int(buf['x'] * scale)
                buf_y = oy + img_h - int(buf['y'] * scale)  # Flip Y axis
                
                # Draw connection from parent buffer (if exists)
                if parent_pos:
                    draw.line([parent_pos[0], parent_pos[1], buf_x, buf_y], 
                             fill=(100, 100, 200), width=2)
                
                # Recursively draw children
                if tree_node.get('left'):
                    draw_tree_connections(tree_node['left'], (buf_x, buf_y))
                if tree_node.get('right'):
                    draw_tree_connections(tree_node['right'], (buf_x, buf_y))
        
        elif tree_node.get('type') == 'sink':
            # Connect DFF to parent buffer
            sink = tree_node.get('sink', {})
            dff_name = sink.get('cell_name', '')
            if dff_name in dff_dict and parent_pos:
                dff = dff_dict[dff_name]
                dff_x = ox + int(dff['x'] * scale)
                dff_y = oy + img_h - int(dff['y'] * scale)  # Flip Y axis
                draw.line([parent_pos[0], parent_pos[1], dff_x, dff_y], 
                         fill=(150, 150, 150), width=1)
        
        elif tree_node.get('type') == 'group':
            # Connect all sinks in group to parent
            for sink in tree_node.get('sinks', []):
                dff_name = sink.get('cell_name', '')
                if dff_name in dff_dict and parent_pos:
                    dff = dff_dict[dff_name]
                    dff_x = ox + int(dff['x'] * scale)
                    dff_y = oy + img_h - int(dff['y'] * scale)  # Flip Y axis
                    draw.line([parent_pos[0], parent_pos[1], dff_x, dff_y], 
                             fill=(150, 150, 150), width=1)
    
    # Draw the actual tree structure
    root_tree = cts_tree.get('tree')
    if root_tree:
        # Find root position (clock input - use center of die or first buffer)
        if root_tree.get('type') == 'buffer':
            root_buf_slot = root_tree['buffer_slot']
            if root_buf_slot in buffer_dict:
                root_buf = buffer_dict[root_buf_slot]
                root_x = ox + int(root_buf['x'] * scale)
                root_y = oy + img_h - int(root_buf['y'] * scale)
                # Draw root clock input point
                clock_x = ox + img_w // 2
                clock_y = oy + 20
                draw.ellipse([clock_x - 5, clock_y - 5, clock_x + 5, clock_y + 5],
                           fill=(255, 0, 0), outline='black', width=2)
                draw.line([clock_x, clock_y, root_x, root_y], 
                         fill=(200, 0, 0), width=2)
                draw_tree_connections(root_tree, (root_x, root_y))
        else:
            # Single DFF or group - connect directly
            draw_tree_connections(root_tree, None)
    else:
        # Fallback: use nearest neighbor if tree structure not available
        for buf in buffers:
            buf_x = ox + int(buf['x'] * scale)
            buf_y = oy + img_h - int(buf['y'] * scale)
            nearest_dffs = sorted(dffs, 
                                 key=lambda d: ((d['x'] - buf['x'])**2 + (d['y'] - buf['y'])**2)**0.5)[:2]
            for dff in nearest_dffs:
                dff_x = ox + int(dff['x'] * scale)
                dff_y = oy + img_h - int(dff['y'] * scale)
                draw.line([buf_x, buf_y, dff_x, dff_y], fill=(150, 150, 150), width=1)
    
    # Legend
    legend_x = ox + img_w - 200
    legend_y = oy + 20
    
    draw.ellipse([legend_x, legend_y, legend_x + 12, legend_y + 12],
                fill=(186, 85, 211), outline='black')
    draw.text((legend_x + 20, legend_y - 2), "DFF", font=font_small, fill='black')
    
    legend_y += 20
    draw.rectangle([legend_x, legend_y, legend_x + 12, legend_y + 12],
                  fill=(135, 206, 235), outline='black')
    draw.text((legend_x + 20, legend_y - 2), "Buffer", font=font_small, fill='black')
    
    # Draw axis labels with coordinate values
    # X-axis labels (bottom)
    axis_y = oy + img_h + 20
    tick_length = 5
    num_ticks = 10
    
    # X-axis ticks and labels
    for i in range(num_ticks + 1):
        x_pos = ox + int((i / num_ticks) * img_w)
        x_value = (i / num_ticks) * die_w
        
        # Draw tick
        draw.line([x_pos, axis_y, x_pos, axis_y + tick_length], fill='black', width=1)
        
        # Draw label
        label_text = f"{x_value:.0f}"
        draw.text((x_pos - 15, axis_y + tick_length + 2), label_text, 
                 font=font_small, fill='black')
    
    # X-axis label
    draw.text((ox + img_w // 2 - 30, axis_y + tick_length + 20), "X (μm)", 
             font=font, fill='black')
    
    # Y-axis labels (left side)
    axis_x = ox - 60
    for i in range(num_ticks + 1):
        y_pos = oy + img_h - int((i / num_ticks) * img_h)
        y_value = (i / num_ticks) * die_h
        
        # Draw tick
        draw.line([axis_x, y_pos, axis_x + tick_length, y_pos], fill='black', width=1)
        
        # Draw label
        label_text = f"{y_value:.0f}"
        draw.text((axis_x - 40, y_pos - 6), label_text, 
                 font=font_small, fill='black')
    
    # Y-axis label (rotated)
    y_label_y = oy + img_h // 2
    # Note: PIL doesn't support rotated text easily, so we'll just place it normally
    draw.text((axis_x - 50, y_label_y), "Y (μm)", 
             font=font, fill='black')
    
    # Add scale bar
    scale_bar_um = 100
    scale_bar_px = int(scale_bar_um * scale)
    bar_x = ox
    bar_y = oy + img_h + 60
    
    draw.rectangle([bar_x, bar_y, bar_x + scale_bar_px, bar_y + 8],
                  fill='black')
    draw.text((bar_x, bar_y + 12), f"{scale_bar_um} μm", 
             font=font_small, fill='black')
    
    # Add dimension info
    dim_y = oy + img_h + 80
    draw.text((ox, dim_y), f"Die: {die_w:.1f} × {die_h:.1f} μm",
             font=font_small, fill=(100, 100, 100))
    
    # Save
    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path, 'PNG', optimize=True)
    print(f"\n  Saved: {output_path}")


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'cts':
        if len(sys.argv) < 3:
            print("Usage: python visualize.py cts <design_name>")
            sys.exit(1)
        design_name = sys.argv[2]
        output_path = Path('build') / design_name / f'{design_name}_cts_tree.png'
        visualize_cts_tree(design_name, output_path)
    else:
        main()
