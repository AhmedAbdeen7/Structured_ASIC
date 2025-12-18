#!/usr/bin/env python3
"""
Comprehensive CTS Debugging Tool

This script captures all CTS state information, analyzes the tree structure,
and generates diagnostic reports to understand why the visualization looks
the way it does.
"""

import sys
import json
import math
from pathlib import Path
from typing import Dict, List, Set, Tuple, Any, Optional
from collections import defaultdict


class CTSDebugger:
    def __init__(self, design_name: str):
        self.design_name = design_name
        self.build_dir = Path('build') / design_name
        self.map_file = self.build_dir / f'{design_name}.map'
        self.report_lines = []
        
    def log(self, msg: str, level=0):
        """Add line to report"""
        indent = "  " * level
        line = f"{indent}{msg}"
        self.report_lines.append(line)
        print(line)
    
    def analyze(self):
        """Run complete analysis"""
        print("="*80)
        print(f"CTS Debugging Analysis: {self.design_name}")
        print("="*80)
        print()
        
        if not self.map_file.exists():
            print(f"Error: Placement map not found: {self.map_file}")
            print("  Run eco_generator.py first to generate CTS")
            return
        
        # Load data
        with open(self.map_file, 'r') as f:
            placement_data = json.load(f)
        
        placement = placement_data.get('placement', {})
        cts_tree_data = placement_data.get('cts_tree', {})
        cts_buffers = placement_data.get('cts_buffers', [])
        
        # Part 1: Capture Actual State
        self.log("PART 1: CAPTURE ACTUAL STATE", 0)
        self.log("="*80, 0)
        self._analyze_dffs(placement)
        self._analyze_buffers(placement, cts_buffers, cts_tree_data)
        self._analyze_tree_structure(cts_tree_data)
        self._analyze_spatial_distribution(placement, cts_tree_data)
        
        # Part 2: Algorithm Tracing
        self.log("", 0)
        self.log("PART 2: ALGORITHM TRACING", 0)
        self.log("="*80, 0)
        self._trace_algorithm(cts_tree_data, placement)
        
        # Part 3: Diagnosis
        self.log("", 0)
        self.log("PART 3: DIAGNOSIS", 0)
        self.log("="*80, 0)
        self._diagnose_issues(placement, cts_tree_data, cts_buffers)
        
        # Save report
        self._save_report()
    
    def _analyze_dffs(self, placement: Dict):
        """1.1 DFF Count Analysis"""
        self.log("1.1 DFF Count", 0)
        
        dffs = []
        for cell_name, place_info in placement.items():
            if 'dfbbp' in place_info.get('cell_type', '').lower():
                dffs.append({
                    'name': cell_name,
                    'x': place_info.get('x', 0),
                    'y': place_info.get('y', 0)
                })
        
        self.log(f"Total DFFs in design: {len(dffs)}", 1)
        
        # Calculate bounding box
        if dffs:
            xs = [d['x'] for d in dffs]
            ys = [d['y'] for d in dffs]
            min_x, max_x = min(xs), max(xs)
            min_y, max_y = min(ys), max(ys)
            center_x = (min_x + max_x) / 2
            center_y = (min_y + max_y) / 2
            
            self.log(f"DFF Bounding Box:", 1)
            self.log(f"  X: {min_x:.1f} to {max_x:.1f} (center: {center_x:.1f})", 2)
            self.log(f"  Y: {min_y:.1f} to {max_y:.1f} (center: {center_y:.1f})", 2)
            self.log(f"  Spread: {max_x - min_x:.1f} x {max_y - min_y:.1f} um", 2)
            
            self.dff_center = (center_x, center_y)
            self.dff_bbox = (min_x, max_x, min_y, max_y)
        else:
            self.dff_center = (0, 0)
            self.dff_bbox = (0, 0, 0, 0)
        
        self.dffs = dffs
    
    def _analyze_buffers(self, placement: Dict, cts_buffers: List[str], cts_tree: Dict):
        """1.2 Buffer Utilization Analysis"""
        self.log("", 0)
        self.log("1.2 Buffer Utilization", 0)
        
        buffer_assignments = cts_tree.get('buffer_assignments', {})
        self.log(f"Buffers used in CTS: {len(cts_buffers)}", 1)
        self.log(f"Buffer assignments: {len(buffer_assignments)}", 1)
        
        # Analyze by level
        level_counts = defaultdict(int)
        for buf_info in buffer_assignments.values():
            level = buf_info.get('level', -1)
            level_counts[level] += 1
        
        self.log("Buffer distribution by level:", 1)
        for level in sorted(level_counts.keys()):
            count = level_counts[level]
            self.log(f"  Level {level}: {count} buffer(s)", 2)
        
        self.buffer_assignments = buffer_assignments
        self.level_counts = level_counts
    
    def _analyze_tree_structure(self, cts_tree: Dict):
        """1.3 Tree Structure Analysis"""
        self.log("", 0)
        self.log("1.3 Tree Structure", 0)
        
        tree = cts_tree.get('tree')
        if not tree:
            self.log("ERROR: No tree structure found!", 1)
            return
        
        # Calculate depth
        def max_depth(node, current=0):
            if node is None:
                return current
            if node.get('type') == 'buffer':
                left_depth = max_depth(node.get('left'), current + 1)
                right_depth = max_depth(node.get('right'), current + 1)
                return max(left_depth, right_depth)
            return current
        
        depth = max_depth(tree)
        self.log(f"Tree depth: {depth} levels", 1)
        
        # Count DFFs in tree
        def count_dffs(node):
            if node is None:
                return 0
            if node.get('type') == 'sink':
                return 1
            elif node.get('type') == 'group':
                return len(node.get('sinks', []))
            elif node.get('type') == 'buffer':
                return count_dffs(node.get('left')) + count_dffs(node.get('right'))
            return 0
        
        dffs_in_tree = count_dffs(tree)
        self.log(f"DFFs assigned to tree: {dffs_in_tree}", 1)
        self.log(f"Missing DFFs: {len(self.dffs) - dffs_in_tree}", 1)
        
        # Calculate fanout
        def get_fanouts(node):
            if node is None:
                return []
            if node.get('type') == 'buffer':
                # Count children
                children = 0
                if node.get('left'):
                    children += 1
                if node.get('right'):
                    children += 1
                fanouts = [children] if children > 0 else []
                fanouts.extend(get_fanouts(node.get('left')))
                fanouts.extend(get_fanouts(node.get('right')))
                return fanouts
            return []
        
        fanouts = get_fanouts(tree)
        if fanouts:
            max_fanout = max(fanouts)
            min_fanout = min(fanouts)
            avg_fanout = sum(fanouts) / len(fanouts)
            self.log("Fanout statistics:", 1)
            self.log(f"  Max fanout: {max_fanout}", 2)
            self.log(f"  Min fanout: {min_fanout}", 2)
            self.log(f"  Average fanout: {avg_fanout:.2f}", 2)
        
        # Find root
        if tree.get('type') == 'buffer':
            root_slot = tree.get('buffer_slot', 'UNKNOWN')
            root_info = self.buffer_assignments.get(root_slot, {})
            root_x = root_info.get('x', 0)
            root_y = root_info.get('y', 0)
            self.log(f"Root buffer: {root_slot}", 1)
            self.log(f"Root location: ({root_x:.1f}, {root_y:.1f})", 1)
            
            # Distance from DFF center
            if hasattr(self, 'dff_center'):
                cx, cy = self.dff_center
                dist = math.sqrt((root_x - cx)**2 + (root_y - cy)**2)
                self.log(f"Distance from DFF center: {dist:.1f} um", 1)
        
        self.tree = tree
        self.tree_depth = depth
    
    def _analyze_spatial_distribution(self, placement: Dict, cts_tree: Dict):
        """1.4 Spatial Distribution Analysis"""
        self.log("", 0)
        self.log("1.4 Spatial Distribution", 0)
        
        buffer_assignments = cts_tree.get('buffer_assignments', {})
        
        # Analyze by level
        for level in sorted(self.level_counts.keys()):
            buffers_at_level = [
                (slot, info) for slot, info in buffer_assignments.items()
                if info.get('level') == level
            ]
            
            if not buffers_at_level:
                continue
            
            xs = [info['x'] for _, info in buffers_at_level]
            ys = [info['y'] for _, info in buffers_at_level]
            
            center_x = sum(xs) / len(xs)
            center_y = sum(ys) / len(ys)
            spread_x = max(xs) - min(xs)
            spread_y = max(ys) - min(ys)
            
            self.log(f"Level {level} buffers (count: {len(buffers_at_level)}):", 1)
            self.log(f"  Center: ({center_x:.1f}, {center_y:.1f})", 2)
            self.log(f"  Spread: X: {spread_x:.1f}, Y: {spread_y:.1f} um", 2)
    
    def _trace_algorithm(self, cts_tree: Dict, placement: Dict):
        """2. Algorithm Tracing"""
        self.log("2.1 Tree Structure (Text Representation)", 0)
        self._print_tree_structure(cts_tree.get('tree'), "", True, 0)
        
        self.log("", 0)
        self.log("2.2 Path Analysis", 0)
        self._analyze_paths(cts_tree.get('tree'), placement)
    
    def _print_tree_structure(self, node, prefix, is_last, level):
        """Print tree in ASCII format"""
        if node is None:
            return
        
        connector = "└── " if is_last else "├── "
        
        if node.get('type') == 'buffer':
            buf_slot = node.get('buffer_slot', 'UNKNOWN')
            x = node.get('x', 0)
            y = node.get('y', 0)
            self.log(f"{prefix}{connector}BUFFER: {buf_slot} (L{level})", 0)
            self.log(f"{prefix}{'    ' if is_last else '│   '}  ({x:.1f}, {y:.1f})", 0)
            
            left = node.get('left')
            right = node.get('right')
            children = [c for c in [left, right] if c is not None]
            
            for i, child in enumerate(children):
                is_last_child = (i == len(children) - 1)
                child_prefix = prefix + ('    ' if is_last else '│   ')
                self._print_tree_structure(child, child_prefix, is_last_child, level + 1)
        
        elif node.get('type') == 'sink':
            sink = node.get('sink', {})
            dff_name = sink.get('cell_name', 'UNKNOWN')
            x = sink.get('x', 0)
            y = sink.get('y', 0)
            short_name = dff_name.split('.')[-1] if '.' in dff_name else dff_name
            if len(short_name) > 50:
                short_name = short_name[:47] + "..."
            self.log(f"{prefix}{connector}DFF: {short_name}", 0)
            self.log(f"{prefix}{'    ' if is_last else '│   '}  ({x:.1f}, {y:.1f})", 0)
    
    def _analyze_paths(self, tree, placement: Dict):
        """Analyze paths from root to DFFs"""
        def extract_all_dffs(node, paths=None, current_path=None):
            if paths is None:
                paths = []
            if current_path is None:
                current_path = []
            
            if node is None:
                return paths
            
            if node.get('type') == 'buffer':
                buf_slot = node.get('buffer_slot', '')
                new_path = current_path + [buf_slot]
                paths = extract_all_dffs(node.get('left'), paths, new_path)
                paths = extract_all_dffs(node.get('right'), paths, new_path)
            elif node.get('type') == 'sink':
                sink = node.get('sink', {})
                dff_name = sink.get('cell_name', '')
                paths.append({
                    'dff': dff_name,
                    'path': current_path,
                    'length': len(current_path)
                })
            elif node.get('type') == 'group':
                for sink in node.get('sinks', []):
                    dff_name = sink.get('cell_name', '')
                    paths.append({
                        'dff': dff_name,
                        'path': current_path,
                        'length': len(current_path)
                    })
            
            return paths
        
        paths = extract_all_dffs(tree)
        
        if paths:
            lengths = [p['length'] for p in paths]
            min_len = min(lengths)
            max_len = max(lengths)
            avg_len = sum(lengths) / len(lengths)
            
            self.log(f"Path length statistics:", 1)
            self.log(f"  Min path length: {min_len} hops", 2)
            self.log(f"  Max path length: {max_len} hops", 2)
            self.log(f"  Average path length: {avg_len:.2f} hops", 2)
            self.log(f"  Path length spread: {max_len - min_len} hops", 2)
            
            # Show sample paths
            self.log("Sample paths (first 5):", 1)
            for i, path_info in enumerate(paths[:5]):
                dff_short = path_info['dff'].split('.')[-1][:30]
                self.log(f"  Path {i+1}: {len(path_info['path'])} hops to {dff_short}", 2)
    
    def _diagnose_issues(self, placement: Dict, cts_tree: Dict, cts_buffers: List[str]):
        """3. Diagnosis Decision Tree"""
        self.log("3.1 Coverage Check", 0)
        
        # Q1: Are all DFFs assigned?
        tree = cts_tree.get('tree')
        def count_dffs_in_tree(node):
            if node is None:
                return 0
            if node.get('type') == 'sink':
                return 1
            elif node.get('type') == 'group':
                return len(node.get('sinks', []))
            elif node.get('type') == 'buffer':
                return count_dffs_in_tree(node.get('left')) + count_dffs_in_tree(node.get('right'))
            return 0
        
        dffs_in_tree = count_dffs_in_tree(tree) if tree else 0
        all_covered = (dffs_in_tree == len(self.dffs))
        
        self.log(f"Q1: Are all DFFs assigned?", 1)
        self.log(f"  DFFs in design: {len(self.dffs)}", 2)
        self.log(f"  DFFs in tree: {dffs_in_tree}", 2)
        self.log(f"  Status: {'✓ YES' if all_covered else '✗ NO'}", 2)
        
        if not all_covered:
            self.log("  ISSUE: DFFs not fully covered - check recursion base case", 2)
        
        # Q2: Is tree a linear chain?
        def is_linear_chain(node):
            if node is None:
                return True
            if node.get('type') == 'buffer':
                left = node.get('left')
                right = node.get('right')
                # Linear if only one child
                has_left = left is not None
                has_right = right is not None
                if has_left and not has_right:
                    return is_linear_chain(left)
                if has_right and not has_left:
                    return is_linear_chain(right)
                if not has_left and not has_right:
                    return True
                return False
            return True
        
        is_linear = is_linear_chain(tree) if tree else False
        
        self.log("", 0)
        self.log("Q2: Is tree a linear chain?", 1)
        self.log(f"  Status: {'✗ YES (PROBLEM)' if is_linear else '✓ NO (GOOD)'}", 2)
        
        if is_linear:
            self.log("  ISSUE: Tree is linear chain - verify partitioning logic", 2)
        
        # Q3: Is root near center?
        if tree and tree.get('type') == 'buffer':
            root_slot = tree.get('buffer_slot', '')
            root_info = self.buffer_assignments.get(root_slot, {})
            root_x = root_info.get('x', 0)
            root_y = root_info.get('y', 0)
            
            if hasattr(self, 'dff_center'):
                cx, cy = self.dff_center
                dist = math.sqrt((root_x - cx)**2 + (root_y - cy)**2)
                min_x, max_x, min_y, max_y = self.dff_bbox
                die_width = max_x - min_x
                die_height = max_y - min_y
                max_dim = max(die_width, die_height)
                percent_dist = (dist / max_dim) * 100 if max_dim > 0 else 0
                
                self.log("", 0)
                self.log("Q3: Is root buffer near geometric center?", 1)
                self.log(f"  Root: ({root_x:.1f}, {root_y:.1f})", 2)
                self.log(f"  DFF Center: ({cx:.1f}, {cy:.1f})", 2)
                self.log(f"  Distance: {dist:.1f} um ({percent_dist:.1f}% of die)", 2)
                self.log(f"  Status: {'✓ YES' if percent_dist < 20 else '✗ NO (too far)'}", 2)
                
                if percent_dist >= 20:
                    self.log("  ISSUE: Root not centered - check centroid calculation", 2)
        
        # Q4: Is tree depth reasonable?
        self.log("", 0)
        self.log("Q4: Is tree depth reasonable?", 1)
        expected_depth = math.ceil(math.log2(len(self.dffs))) if len(self.dffs) > 0 else 0
        expected_range = (expected_depth, expected_depth + 2)
        depth_ok = expected_range[0] <= self.tree_depth <= expected_range[1]
        
        self.log(f"  Actual depth: {self.tree_depth} levels", 2)
        self.log(f"  Expected range: {expected_range[0]}-{expected_range[1]} levels", 2)
        self.log(f"  Status: {'✓ YES' if depth_ok else '✗ NO'}", 2)
        
        if not depth_ok:
            if self.tree_depth > expected_range[1]:
                self.log("  ISSUE: Tree too deep - check base case (maybe too restrictive)", 2)
            else:
                self.log("  ISSUE: Tree too shallow - check base case (maybe too loose)", 2)
        
        # Q5: Is branching balanced?
        self.log("", 0)
        self.log("Q5: Is branching balanced?", 1)
        if hasattr(self, 'level_counts'):
            level_0_count = self.level_counts.get(0, 0)
            level_1_count = self.level_counts.get(1, 0)
            expected_l1 = 2  # Binary tree should have 2 at level 1
            
            self.log(f"  Level 0 (root): {level_0_count} buffer(s)", 2)
            self.log(f"  Level 1: {level_1_count} buffer(s) (expected: {expected_l1})", 2)
            self.log(f"  Status: {'✓ YES' if level_1_count == expected_l1 else '✗ NO'}", 2)
    
    def _save_report(self):
        """Save diagnostic report to file"""
        report_file = self.build_dir / f'{self.design_name}_cts_debug_report.txt'
        with open(report_file, 'w') as f:
            f.write('\n'.join(self.report_lines))
        
        print()
        print("="*80)
        print(f"Diagnostic report saved: {report_file}")
        print("="*80)


def main():
    if len(sys.argv) < 2:
        print("Usage: python debug_cts.py <design_name>")
        print("Example: python debug_cts.py arith")
        sys.exit(1)
    
    design_name = sys.argv[1]
    debugger = CTSDebugger(design_name)
    debugger.analyze()


if __name__ == '__main__':
    main()

