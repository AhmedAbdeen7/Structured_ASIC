#!/usr/bin/env python3
"""
Print CTS Tree Structure in Human-Readable Format

This script loads the CTS tree from the placement map and prints
it in a hierarchical text format for easy verification.
"""

import sys
import json
from pathlib import Path


def print_tree_node(node, prefix="", is_last=True, level=0):
    """Recursively print tree node with ASCII tree structure"""
    if node is None:
        return
    
    # Determine connector
    connector = "└── " if is_last else "├── "
    
    if node.get('type') == 'buffer':
        buf_slot = node.get('buffer_slot', 'UNKNOWN')
        x = node.get('x', 0)
        y = node.get('y', 0)
        print(f"{prefix}{connector}BUFFER: {buf_slot}")
        print(f"{prefix}{'    ' if is_last else '│   '}  Position: ({x:.1f}, {y:.1f})")
        print(f"{prefix}{'    ' if is_last else '│   '}  Level: {level}")
        
        # Process children
        left = node.get('left')
        right = node.get('right')
        children = [c for c in [left, right] if c is not None]
        
        for i, child in enumerate(children):
            is_last_child = (i == len(children) - 1)
            child_prefix = prefix + ('    ' if is_last else '│   ')
            print_tree_node(child, child_prefix, is_last_child, level + 1)
    
    elif node.get('type') == 'sink':
        sink = node.get('sink', {})
        dff_name = sink.get('cell_name', 'UNKNOWN')
        x = sink.get('x', 0)
        y = sink.get('y', 0)
        # Shorten DFF name for readability
        short_name = dff_name.split('.')[-1] if '.' in dff_name else dff_name
        if len(short_name) > 40:
            short_name = short_name[:37] + "..."
        print(f"{prefix}{connector}DFF: {short_name}")
        print(f"{prefix}{'    ' if is_last else '│   '}  Position: ({x:.1f}, {y:.1f})")
    
    elif node.get('type') == 'group':
        sinks = node.get('sinks', [])
        print(f"{prefix}{connector}GROUP: {len(sinks)} DFFs")
        for i, sink in enumerate(sinks):
            dff_name = sink.get('cell_name', 'UNKNOWN')
            x = sink.get('x', 0)
            y = sink.get('y', 0)
            short_name = dff_name.split('.')[-1] if '.' in dff_name else dff_name
            if len(short_name) > 40:
                short_name = short_name[:37] + "..."
            is_last_sink = (i == len(sinks) - 1)
            sink_connector = "└── " if is_last_sink else "├── "
            print(f"{prefix}{'    ' if is_last else '│   '}{sink_connector}DFF: {short_name} ({x:.1f}, {y:.1f})")


def analyze_tree_stats(tree_node, stats=None, level=0):
    """Analyze tree statistics"""
    if stats is None:
        stats = {
            'max_depth': 0,
            'buffer_count': 0,
            'dff_count': 0,
            'level_counts': {}
        }
    
    if tree_node is None:
        return stats
    
    stats['max_depth'] = max(stats['max_depth'], level)
    
    if tree_node.get('type') == 'buffer':
        stats['buffer_count'] += 1
        stats['level_counts'][level] = stats['level_counts'].get(level, 0) + 1
        
        # Process children
        left = tree_node.get('left')
        right = tree_node.get('right')
        analyze_tree_stats(left, stats, level + 1)
        analyze_tree_stats(right, stats, level + 1)
    
    elif tree_node.get('type') == 'sink':
        stats['dff_count'] += 1
    
    elif tree_node.get('type') == 'group':
        sinks = tree_node.get('sinks', [])
        stats['dff_count'] += len(sinks)
    
    return stats


def main():
    if len(sys.argv) < 2:
        print("Usage: python print_cts_tree.py <design_name>")
        print("Example: python print_cts_tree.py arith")
        sys.exit(1)
    
    design_name = sys.argv[1]
    build_dir = Path('build') / design_name
    map_file = build_dir / f'{design_name}.map'
    
    if not map_file.exists():
        print(f"Error: Placement map not found: {map_file}")
        print("  Run eco_generator.py first to generate CTS")
        sys.exit(1)
    
    # Load placement data
    with open(map_file, 'r') as f:
        placement_data = json.load(f)
    
    cts_tree = placement_data.get('cts_tree', {})
    tree = cts_tree.get('tree')
    
    if not tree:
        print("Error: No CTS tree found in placement map")
        sys.exit(1)
    
    print("="*80)
    print(f"CTS Tree Structure: {design_name}")
    print("="*80)
    print()
    
    # Print tree structure
    print("Tree Hierarchy:")
    print()
    print_tree_node(tree, "", True, 0)
    
    print()
    print("="*80)
    print("Tree Statistics:")
    print("="*80)
    
    # Analyze statistics
    stats = analyze_tree_stats(tree)
    
    print(f"Maximum Depth: {stats['max_depth']} levels")
    print(f"Total Buffers: {stats['buffer_count']}")
    print(f"Total DFFs: {stats['dff_count']}")
    print()
    print("Buffers by Level:")
    for level in sorted(stats['level_counts'].keys()):
        count = stats['level_counts'][level]
        print(f"  Level {level}: {count} buffer(s)")
    
    print()
    print("="*80)
    
    # Print buffer assignments
    buffer_assignments = cts_tree.get('buffer_assignments', {})
    if buffer_assignments:
        print("Buffer Details:")
        print("="*80)
        for buf_slot in sorted(buffer_assignments.keys()):
            buf_info = buffer_assignments[buf_slot]
            print(f"  {buf_slot}:")
            print(f"    Position: ({buf_info['x']:.1f}, {buf_info['y']:.1f})")
            print(f"    Type: {buf_info.get('cell_type', 'unknown')}")
            print(f"    Level: {buf_info.get('level', 'unknown')}")
        print("="*80)


if __name__ == '__main__':
    main()

