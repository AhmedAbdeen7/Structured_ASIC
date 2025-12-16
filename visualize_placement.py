"""
Placement visualization functions.

This module provides functions to visualize placement results:
- Density heatmaps showing cell distribution across the chip
- Net length histograms showing HPWL distribution
"""

import os
import numpy as np
import matplotlib.pyplot as plt
import yaml
from pathlib import Path
from typing import Dict, Any, Tuple


# Get parent directory for fabric file access
# The script is in the project root, so parent_dir is the same as script directory
parent_dir = os.path.dirname(os.path.abspath(__file__))


def get_position(placement, cell):
    """
    Extract (x, y) position from placement, handling both dict and tuple formats.
    
    Args:
        placement: Dictionary {cell_name: (x, y)} or {cell_name: {x, y, ...}}
        cell: Cell name
    
    Returns:
        tuple: (x, y) coordinates
    """
    pos = placement[cell]
    if isinstance(pos, dict):
        return (pos['x'], pos['y'])
    else:
        return pos


def get_all_net_hpwls(placement, nets_by_cell):
    """
    Calculate HPWL for each individual net.
    
    Args:
        placement: Dictionary {cell_name: (x, y)} or {cell_name: {x, y, ...}}
        nets_by_cell: Dictionary mapping cells to their nets
    
    Returns:
        list: List of HPWL values (one per net)
    """
    all_nets = set()
    for cell_nets in nets_by_cell.values():
        for net in cell_nets:
            all_nets.add(tuple(net))
    
    net_hpwls = []
    for net in all_nets:
        xs = []
        ys = []
        for cell in net:
            if cell in placement:
                x, y = get_position(placement, cell)
                xs.append(x)
                ys.append(y)
        
        if xs and ys:
            hpwl = max(xs) - min(xs) + max(ys) - min(ys)
            net_hpwls.append(hpwl)
    
    return net_hpwls


def load_fabric_dimensions():
    """
    Load fabric die dimensions from fabric.yaml.
    
    Returns:
        tuple: (die_width_um, die_height_um)
    """
    fabric_path = Path(parent_dir) / 'fabric' / 'fabric.yaml'
    try:
        with open(fabric_path, 'r') as f:
            fabric_data = yaml.safe_load(f)
        
        # Get site dimensions
        site_info = fabric_data.get('fabric_info', {}).get('site_dimensions_um', {})
        site_w = site_info.get('width', 0.46)
        site_h = site_info.get('height', 2.72)
        
        # Get fabric layout
        layout = fabric_data.get('fabric_layout', {})
        tiles_x = layout.get('tiles_x', 36)
        tiles_y = layout.get('tiles_y', 90)
        
        # Get tile definition
        tile_def = fabric_data.get('tile_definition', {})
        tile_dims = tile_def.get('dimensions_sites', {})
        tile_w_sites = tile_dims.get('width', 60)
        tile_h_sites = tile_dims.get('height', 4)
        
        # Calculate die size
        die_w = tiles_x * tile_w_sites * site_w
        die_h = tiles_y * tile_h_sites * site_h
        
        return die_w, die_h
    except Exception as e:
        print(f"Warning: Could not load fabric dimensions: {e}")
        print("  Using default values: 993.6 x 979.2 um")
        return 993.6, 979.2


def create_density_heatmap(placement, output_path, design_name, die_w=993.6, die_h=979.2):
    """
    Create a 2D histogram (heatmap) showing placement density.
    
    This function creates a heatmap visualization where color intensity represents
    the density of placed cells across the chip area.
    
    Args:
        placement: Dictionary {cell_name: (x, y)} or {cell_name: {x, y, ...}}
        output_path: Path to save PNG file
        design_name: Design name for title
        die_w: Die width in microns
        die_h: Die height in microns
    """
    # Extract cell positions from placement dictionary
    xs = []
    ys = []
    for cell_name in placement.keys():
        x, y = get_position(placement, cell_name)
        xs.append(x)
        ys.append(y)
    
    # Validate data
    if not xs or not ys:
        print(f"Warning: No placement data for heatmap (design: {design_name})")
        return
    
    if len(xs) != len(ys):
        print(f"Error: Mismatch in position data lengths")
        return
    
    # Create figure with appropriate size
    fig, ax = plt.subplots(figsize=(12, 10))
    
    # Calculate bin sizes for 2D histogram
    # Use ~20um per bin for reasonable resolution
    bin_size_um = 20.0
    bins_x = max(50, int(die_w / bin_size_um))
    bins_y = max(50, int(die_h / bin_size_um))
    
    # Create 2D histogram of cell positions
    # This counts how many cells fall into each spatial bin
    histogram, x_edges, y_edges = np.histogram2d(
        xs, ys,
        bins=[bins_x, bins_y],
        range=[[0, die_w], [0, die_h]]
    )
    
    # Transpose histogram for correct orientation (imshow expects row-major)
    histogram = histogram.T
    
    # Create heatmap using imshow
    # YlOrRd colormap: Yellow (low density) -> Orange -> Red (high density)
    im = ax.imshow(
        histogram,
        origin='lower',
        aspect='auto',
        extent=[0, die_w, 0, die_h],
        cmap='YlOrRd',
        interpolation='nearest'
    )
    
    # Set axis labels and title
    ax.set_xlabel('X Position (um)', fontsize=12, fontweight='bold')
    ax.set_ylabel('Y Position (um)', fontsize=12, fontweight='bold')
    ax.set_title(f'Placement Density Heatmap - {design_name}', fontsize=14, fontweight='bold')
    
    # Add colorbar to show density scale
    cbar = plt.colorbar(im, ax=ax, pad=0.02)
    cbar.set_label('Cell Density (cells per bin)', fontsize=11, fontweight='bold')
    
    # Add grid for better readability
    ax.grid(True, alpha=0.3, linestyle='--', linewidth=0.5)
    
    # Add statistics text box
    total_cells = len(placement)
    max_density = np.max(histogram)
    avg_density = np.mean(histogram[histogram > 0]) if np.any(histogram > 0) else 0
    
    stats_text = f'Total cells: {total_cells:,}\n'
    stats_text += f'Die size: {die_w:.1f} x {die_h:.1f} um\n'
    stats_text += f'Max density: {max_density:.1f} cells/bin\n'
    stats_text += f'Avg density: {avg_density:.1f} cells/bin'
    
    ax.text(
        0.02, 0.98,
        stats_text,
        transform=ax.transAxes,
        verticalalignment='top',
        horizontalalignment='left',
        bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.8, edgecolor='black'),
        fontsize=10,
        family='monospace'
    )
    
    # Save figure
    plt.tight_layout()
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(output_path, dpi=150, bbox_inches='tight', facecolor='white')
    plt.close()
    
    print(f"Density heatmap saved to: {output_path}")


def create_net_length_histogram(placement, nets_by_cell, output_path, design_name):
    """
    Create a 1D histogram of all net HPWLs (Half-Perimeter Wire Lengths).
    
    This function visualizes the distribution of net lengths across the design,
    showing how many nets have each HPWL value.
    
    Args:
        placement: Dictionary {cell_name: (x, y)} or {cell_name: {x, y, ...}}
        nets_by_cell: Dictionary mapping cells to their nets
        output_path: Path to save PNG file
        design_name: Design name for title
    """
    # Calculate HPWL for each net
    net_hpwls = get_all_net_hpwls(placement, nets_by_cell)
    
    # Validate data
    if not net_hpwls:
        print(f"Warning: No net HPWL data for histogram (design: {design_name})")
        return
    
    if len(net_hpwls) == 0:
        print(f"Warning: Empty net HPWL list")
        return
    
    # Create figure
    fig, ax = plt.subplots(figsize=(10, 6))
    
    # Calculate appropriate number of bins
    # Use enough bins to show distribution but not too many
    num_nets = len(net_hpwls)
    n_bins = min(50, max(20, num_nets // 10))
    
    # Create histogram
    counts, bins, patches = ax.hist(
        net_hpwls,
        bins=n_bins,
        edgecolor='black',
        linewidth=0.5,
        alpha=0.7
    )
    
    # Color bars by frequency (darker = more nets in that bin)
    # Use viridis colormap for better visibility
    try:
        colormap = plt.colormaps.get_cmap('viridis')
    except AttributeError:
        colormap = plt.cm.get_cmap('viridis')  # Fallback for older matplotlib
    
    # Normalize counts for colormap
    if max(counts) > 0:
        normalized_counts = counts / max(counts)
        for count, patch in zip(normalized_counts, patches):
            patch.set_facecolor(colormap(count))
    
    # Set axis labels and title
    ax.set_xlabel('Net HPWL (um)', fontsize=12, fontweight='bold')
    ax.set_ylabel('Number of Nets', fontsize=12, fontweight='bold')
    ax.set_title(f'Net Length Distribution - {design_name}', fontsize=14, fontweight='bold')
    
    # Add grid for better readability
    ax.grid(True, alpha=0.3, axis='y', linestyle='--', linewidth=0.5)
    
    # Calculate statistics
    mean_hpwl = np.mean(net_hpwls)
    median_hpwl = np.median(net_hpwls)
    std_hpwl = np.std(net_hpwls)
    max_hpwl = np.max(net_hpwls)
    min_hpwl = np.min(net_hpwls)
    total_hpwl = sum(net_hpwls)
    
    # Calculate percentiles
    p25 = np.percentile(net_hpwls, 25)
    p75 = np.percentile(net_hpwls, 75)
    
    # Create statistics text
    stats_text = f'Total nets: {len(net_hpwls):,}\n'
    stats_text += f'Total HPWL: {total_hpwl:,.2f} um\n'
    stats_text += f'Mean HPWL: {mean_hpwl:.2f} um\n'
    stats_text += f'Median HPWL: {median_hpwl:.2f} um\n'
    stats_text += f'Std Dev: {std_hpwl:.2f} um\n'
    stats_text += f'Min HPWL: {min_hpwl:.2f} um\n'
    stats_text += f'Max HPWL: {max_hpwl:.2f} um\n'
    stats_text += f'25th %ile: {p25:.2f} um\n'
    stats_text += f'75th %ile: {p75:.2f} um'
    
    # Add statistics text box
    ax.text(
        0.98, 0.98,
        stats_text,
        transform=ax.transAxes,
        verticalalignment='top',
        horizontalalignment='right',
        bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.8, edgecolor='black'),
        fontsize=9,
        family='monospace'
    )
    
    # Add vertical lines for mean and median
    ax.axvline(mean_hpwl, color='red', linestyle='--', linewidth=2, alpha=0.7, label=f'Mean: {mean_hpwl:.2f} um')
    ax.axvline(median_hpwl, color='blue', linestyle='--', linewidth=2, alpha=0.7, label=f'Median: {median_hpwl:.2f} um')
    ax.legend(loc='upper left', fontsize=9)
    
    # Save figure
    plt.tight_layout()
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(output_path, dpi=150, bbox_inches='tight', facecolor='white')
    plt.close()
    
    print(f"Net length histogram saved to: {output_path}")

