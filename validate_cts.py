#!/usr/bin/env python3
"""
Comprehensive CTS Validation Script

This script validates the Clock Tree Synthesis implementation against
all requirements from the validation checklist.
"""

import sys
import json
import re
from pathlib import Path
from typing import Dict, List, Set, Tuple, Any, Optional
from collections import defaultdict

# Color codes for terminal output
GREEN = '\033[92m'
RED = '\033[91m'
YELLOW = '\033[93m'
BLUE = '\033[94m'
RESET = '\033[0m'
BOLD = '\033[1m'


class CTSValidator:
    def __init__(self, design_name: str):
        self.design_name = design_name
        self.build_dir = Path('build') / design_name
        self.errors = []
        self.warnings = []
        self.info = []
        
    def log_error(self, msg: str):
        self.errors.append(msg)
        print(f"{RED}✗ ERROR:{RESET} {msg}")
    
    def log_warning(self, msg: str):
        self.warnings.append(msg)
        print(f"{YELLOW}⚠ WARNING:{RESET} {msg}")
    
    def log_info(self, msg: str):
        self.info.append(msg)
        print(f"{BLUE}ℹ INFO:{RESET} {msg}")
    
    def log_success(self, msg: str):
        print(f"{GREEN}✓{RESET} {msg}")
    
    def validate(self) -> bool:
        """Run all validation checks"""
        print(f"\n{BOLD}{'='*80}{RESET}")
        print(f"{BOLD}CTS Validation for Design: {self.design_name}{RESET}")
        print(f"{BOLD}{'='*80}{RESET}\n")
        
        # Load required files
        if not self._load_files():
            return False
        
        # Run validation checks
        print(f"\n{BOLD}1. CTS Algorithm Correctness{RESET}")
        print("-" * 80)
        self._validate_algorithm_correctness()
        
        print(f"\n{BOLD}2. Implementation Verification{RESET}")
        print("-" * 80)
        self._validate_implementation()
        
        print(f"\n{BOLD}3. Integration with Placement & Netlist{RESET}")
        print("-" * 80)
        self._validate_integration()
        
        print(f"\n{BOLD}4. ECO Integration{RESET}")
        print("-" * 80)
        self._validate_eco()
        
        print(f"\n{BOLD}5. Visualization Validation{RESET}")
        print("-" * 80)
        self._validate_visualization()
        
        # Print summary
        print(f"\n{BOLD}{'='*80}{RESET}")
        print(f"{BOLD}Validation Summary{RESET}")
        print(f"{BOLD}{'='*80}{RESET}")
        print(f"{GREEN}✓ Passed:{RESET} {len(self.info)} checks")
        print(f"{YELLOW}⚠ Warnings:{RESET} {len(self.warnings)}")
        print(f"{RED}✗ Errors:{RESET} {len(self.errors)}")
        
        if self.errors:
            print(f"\n{RED}{BOLD}Errors found:{RESET}")
            for i, err in enumerate(self.errors, 1):
                print(f"  {i}. {err}")
        
        if self.warnings:
            print(f"\n{YELLOW}{BOLD}Warnings:{RESET}")
            for i, warn in enumerate(self.warnings, 1):
                print(f"  {i}. {warn}")
        
        return len(self.errors) == 0
    
    def _load_files(self) -> bool:
        """Load all required files"""
        files_ok = True
        
        # Placement map
        self.map_file = self.build_dir / f'{self.design_name}.map'
        if not self.map_file.exists():
            self.log_error(f"Placement map not found: {self.map_file}")
            files_ok = False
        else:
            try:
                with open(self.map_file, 'r') as f:
                    self.placement_data = json.load(f)
                self.log_success(f"Loaded placement map: {self.map_file}")
            except Exception as e:
                self.log_error(f"Failed to load placement map: {e}")
                files_ok = False
        
        # Final Verilog
        self.verilog_file = self.build_dir / f'{self.design_name}_final.v'
        if not self.verilog_file.exists():
            self.log_error(f"Final Verilog not found: {self.verilog_file}")
            files_ok = False
        else:
            try:
                with open(self.verilog_file, 'r') as f:
                    self.verilog_content = f.read()
                self.log_success(f"Loaded Verilog: {self.verilog_file}")
            except Exception as e:
                self.log_error(f"Failed to load Verilog: {e}")
                files_ok = False
        
        # Design netlist
        design_file = Path('designs') / f'{self.design_name}_mapped.json'
        if not design_file.exists():
            self.log_error(f"Design netlist not found: {design_file}")
            files_ok = False
        else:
            try:
                with open(design_file, 'r') as f:
                    self.design_data = json.load(f)
                self.log_success(f"Loaded design netlist: {design_file}")
            except Exception as e:
                self.log_error(f"Failed to load design netlist: {e}")
                files_ok = False
        
        return files_ok
    
    def _validate_algorithm_correctness(self):
        """Section 1: Validate CTS algorithm correctness"""
        
        # 1.1 Input Requirements
        placement = self.placement_data.get('placement', {})
        cts_tree = self.placement_data.get('cts_tree', {})
        cts_buffers = self.placement_data.get('cts_buffers', [])
        
        # Check DFF identification
        dff_count = sum(1 for p in placement.values() 
                       if 'dfbbp' in p.get('cell_type', '').lower())
        self.log_info(f"Found {dff_count} DFF instances in placement")
        
        # Check buffer availability
        buffer_count = len(cts_buffers)
        self.log_info(f"Found {buffer_count} CTS buffers used")
        
        if buffer_count == 0 and dff_count > 0:
            self.log_warning("No CTS buffers found but DFFs exist")
        
        # 1.2 Tree Structure Validation
        tree = cts_tree.get('tree') if cts_tree else None
        if tree:
            self.log_success("CTS tree structure exists")
            self._validate_tree_structure(cts_tree, cts_buffers)
        else:
            if dff_count > 0:
                self.log_error("No CTS tree structure found but DFFs exist")
            else:
                self.log_info("No CTS tree (no DFFs in design)")
        
        # 1.3 Coverage Validation
        self._validate_coverage(placement, cts_tree)
        
        # 1.4 Tree Metrics
        if tree:
            self._calculate_tree_metrics(cts_tree)
    
    def _validate_tree_structure(self, cts_tree: Dict, cts_buffers: List[str]):
        """Validate tree is hierarchical, not flat"""
        buffer_assignments = cts_tree.get('buffer_assignments', {})
        tree = cts_tree.get('tree')
        
        if not tree:
            self.log_warning("No tree structure found")
            return
        
        # Check tree has hierarchy
        def count_levels(node, level=0):
            if node is None:
                return level
            if node.get('type') == 'buffer':
                left_level = count_levels(node.get('left'), level + 1)
                right_level = count_levels(node.get('right'), level + 1)
                return max(left_level, right_level)
            elif node.get('type') == 'sink':
                return level
            elif node.get('type') == 'group':
                return level
            return level
        
        max_depth = count_levels(tree)
        if max_depth > 1:
            self.log_success(f"Tree is hierarchical (depth: {max_depth})")
        else:
            self.log_warning("Tree appears flat (depth <= 1)")
        
        # Check for balanced structure
        def count_children(node):
            if node is None:
                return 0
            if node.get('type') == 'buffer':
                left = count_children(node.get('left'))
                right = count_children(node.get('right'))
                return 1 + left + right
            return 1
        
        total_nodes = count_children(tree)
        if total_nodes > 0:
            avg_children = (total_nodes - 1) / max(len(cts_buffers), 1)
            if 1.5 <= avg_children <= 3.0:
                self.log_success(f"Tree appears balanced (avg children: {avg_children:.2f})")
            else:
                self.log_warning(f"Tree may be unbalanced (avg children: {avg_children:.2f})")
    
    def _validate_coverage(self, placement: Dict, cts_tree: Dict):
        """Validate all DFFs are covered"""
        # Find all DFFs
        dffs = {name for name, info in placement.items() 
                if 'dfbbp' in info.get('cell_type', '').lower()}
        
        # Find DFFs in tree
        def extract_dffs(node, dff_set):
            if node is None:
                return
            if node.get('type') == 'sink':
                sink = node.get('sink', {})
                dff_name = sink.get('cell_name', '')
                if dff_name:
                    dff_set.add(dff_name)
            elif node.get('type') == 'group':
                for sink in node.get('sinks', []):
                    dff_name = sink.get('cell_name', '')
                    if dff_name:
                        dff_set.add(dff_name)
            elif node.get('type') == 'buffer':
                extract_dffs(node.get('left'), dff_set)
                extract_dffs(node.get('right'), dff_set)
        
        tree_dffs = set()
        tree = cts_tree.get('tree')
        if tree:
            extract_dffs(tree, tree_dffs)
        
        if len(dffs) == len(tree_dffs):
            self.log_success(f"All {len(dffs)} DFFs are covered by CTS tree")
        else:
            missing = dffs - tree_dffs
            self.log_error(f"Missing DFFs in CTS tree: {len(missing)}")
            if len(missing) <= 5:
                for dff in missing:
                    self.log_error(f"  - {dff}")
        
        # Check for duplicates
        if len(tree_dffs) != len(set(tree_dffs)):
            self.log_error("Duplicate DFFs found in tree")
    
    def _calculate_tree_metrics(self, cts_tree: Dict):
        """Calculate and validate tree metrics"""
        buffer_assignments = cts_tree.get('buffer_assignments', {})
        tree = cts_tree.get('tree')
        
        if not tree or not buffer_assignments:
            return
        
        # Calculate depth (from root to deepest leaf)
        def max_depth(node, current_depth=0):
            if node is None:
                return current_depth
            if node.get('type') == 'buffer':
                # Buffer node: depth increases by 1, check children
                left_depth = max_depth(node.get('left'), current_depth + 1)
                right_depth = max_depth(node.get('right'), current_depth + 1)
                return max(left_depth, right_depth)
            elif node.get('type') == 'sink':
                # Leaf node: return current depth
                return current_depth
            elif node.get('type') == 'group':
                # Group node: return current depth (group is at same level)
                return current_depth
            return current_depth
        
        depth = max_depth(tree)
        self.log_info(f"Tree depth: {depth} levels")
        
        if 3 <= depth <= 6:
            self.log_success(f"Tree depth is reasonable ({depth} levels)")
        elif depth > 10:
            self.log_error(f"Tree depth too large ({depth} levels) - may be linear chain")
        else:
            self.log_warning(f"Tree depth: {depth} (expected 3-6)")
        
        # Calculate branching factor (only for buffer nodes, not leaves)
        def count_fanout(node):
            if node is None:
                return []
            if node.get('type') == 'buffer':
                # Buffer nodes have 2 children (left + right)
                fanouts = [2]
                fanouts.extend(count_fanout(node.get('left')))
                fanouts.extend(count_fanout(node.get('right')))
                return fanouts
            # Sink and group nodes are leaves, don't count them
            return []
        
        fanouts = count_fanout(tree)
        if fanouts:
            avg_fanout = sum(fanouts) / len(fanouts)
            max_fanout = max(fanouts)
            min_fanout = min(fanouts)
            
            self.log_info(f"Branching factor - Avg: {avg_fanout:.2f}, Max: {max_fanout}, Min: {min_fanout}")
            
            if 2.0 <= avg_fanout <= 4.0:
                self.log_success(f"Average branching factor is reasonable ({avg_fanout:.2f})")
            else:
                self.log_warning(f"Average branching factor: {avg_fanout:.2f} (expected 2-4)")
        else:
            self.log_warning("No buffer nodes found for branching factor calculation")
    
    def _validate_implementation(self):
        """Section 2: Validate implementation"""
        
        # 2.1 Check centroid calculation (indirect - verify buffers are near DFFs)
        placement = self.placement_data.get('placement', {})
        cts_tree = self.placement_data.get('cts_tree', {})
        buffer_assignments = cts_tree.get('buffer_assignments', {})
        
        if buffer_assignments:
            # Check buffer positions are reasonable
            dff_positions = [(info['x'], info['y']) 
                           for name, info in placement.items()
                           if 'dfbbp' in info.get('cell_type', '').lower()]
            
            if dff_positions:
                avg_dff_x = sum(p[0] for p in dff_positions) / len(dff_positions)
                avg_dff_y = sum(p[1] for p in dff_positions) / len(dff_positions)
                
                buffer_positions = [(info['x'], info['y']) 
                                  for info in buffer_assignments.values()]
                avg_buf_x = sum(p[0] for p in buffer_positions) / len(buffer_positions)
                avg_buf_y = sum(p[1] for p in buffer_positions) / len(buffer_positions)
                
                dist = ((avg_buf_x - avg_dff_x)**2 + (avg_buf_y - avg_dff_y)**2)**0.5
                self.log_info(f"Average buffer-to-DFF distance: {dist:.1f} μm")
                
                if dist < 500:  # Reasonable threshold
                    self.log_success("Buffers are positioned near DFFs")
                else:
                    self.log_warning(f"Buffers may be far from DFFs (avg distance: {dist:.1f} μm)")
        
        # 2.2 Check recursion termination
        cts_buffers = self.placement_data.get('cts_buffers', [])
        dff_count = sum(1 for p in placement.values() 
                       if 'dfbbp' in p.get('cell_type', '').lower())
        
        if dff_count > 0:
            if len(cts_buffers) < dff_count:
                self.log_success("Recursion terminated correctly (buffers < DFFs)")
            else:
                self.log_warning("More buffers than DFFs - may indicate inefficient tree")
        
        # 2.3 Check buffer availability tracking
        # Exclude CTS buffers from conflict check (they're added after original placement)
        design_placement = {name: info for name, info in placement.items() 
                           if not name.startswith('cts_buf_') and name != 'tie_low_conb'}
        used_slots = {info.get('slot_name') for info in design_placement.values()}
        cts_slots = set(cts_buffers)
        
        conflicts = used_slots & cts_slots
        if conflicts:
            self.log_error(f"CTS buffer conflicts with design cells: {len(conflicts)} conflicts")
            for slot in list(conflicts)[:5]:
                self.log_error(f"  - {slot}")
        else:
            self.log_success("No conflicts between CTS buffers and design cells")
    
    def _validate_integration(self):
        """Section 3: Validate integration with placement & netlist"""
        
        # 3.1 Placement Map Update
        placement = self.placement_data.get('placement', {})
        cts_buffers = self.placement_data.get('cts_buffers', [])
        
        # Check CTS buffers are in placement
        cts_in_placement = sum(1 for name in placement.keys() 
                               if name.startswith('cts_buf_'))
        
        if cts_in_placement == len(cts_buffers):
            self.log_success(f"All {len(cts_buffers)} CTS buffers in placement map")
        else:
            self.log_error(f"CTS buffers mismatch: {cts_in_placement} in placement, {len(cts_buffers)} expected")
        
        # Check for duplicate slots
        slot_names = [info.get('slot_name') for info in placement.values()]
        duplicates = [s for s in slot_names if slot_names.count(s) > 1]
        if duplicates:
            self.log_error(f"Duplicate slot mappings found: {len(set(duplicates))} duplicates")
        else:
            self.log_success("No duplicate slot mappings")
        
        # 3.2 Netlist Generation
        self._validate_verilog_netlist()
    
    def _validate_verilog_netlist(self):
        """Validate Verilog netlist correctness"""
        verilog = self.verilog_content
        
        # Check CTS buffer instantiations
        # Only count buffers that are in the CTS buffer list
        cts_buffers = self.placement_data.get('cts_buffers', [])
        cts_buffer_slots = set(cts_buffers)
        
        # Find all buffer instantiations and check if they're CTS buffers
        buffer_pattern = r'sky130_fd_sc_hd__(clkbuf_4|clkinv_2)\s+(\w+)\s*\('
        all_buffer_matches = re.findall(buffer_pattern, verilog)
        
        # Count only CTS buffers (those in cts_buffers list)
        cts_buffer_instances = [slot for _, slot in all_buffer_matches if slot in cts_buffer_slots]
        
        if len(cts_buffer_instances) == len(cts_buffers):
            self.log_success(f"All {len(cts_buffers)} CTS buffers instantiated in Verilog")
        else:
            self.log_error(f"Buffer instantiation mismatch: {len(cts_buffer_instances)} CTS buffers in Verilog, {len(cts_buffers)} expected")
            self.log_info(f"Total buffers in Verilog: {len(all_buffer_matches)} (includes design buffers)")
        
        # Check clock tree connectivity
        # Look for cts_clk wire declarations
        cts_wire_pattern = r'wire\s+cts_clk_\w+;'
        cts_wires = re.findall(cts_wire_pattern, verilog)
        
        if len(cts_wires) == len(cts_buffers):
            self.log_success(f"All {len(cts_buffers)} CTS clock wires declared")
        else:
            self.log_warning(f"CTS wire count mismatch: {len(cts_wires)} wires, {len(cts_buffers)} buffers")
        
        # Check DFF clock connections
        dff_clk_pattern = r'\.CLK\(cts_clk_\w+\)'
        dff_clk_connections = re.findall(dff_clk_pattern, verilog)
        
        placement = self.placement_data.get('placement', {})
        dff_count = sum(1 for p in placement.values() 
                       if 'dfbbp' in p.get('cell_type', '').lower())
        
        if len(dff_clk_connections) == dff_count:
            self.log_success(f"All {dff_count} DFFs connected to CTS clock")
        else:
            self.log_error(f"DFF clock connection mismatch: {len(dff_clk_connections)} connected, {dff_count} expected")
        
        # Check for floating nets (basic check)
        # Look for wire declarations without assignments
        wire_decl_pattern = r'wire\s+(\w+);'
        wires = set(re.findall(wire_decl_pattern, verilog))
        
        # Check wires are used
        used_wires = set()
        for wire in wires:
            if f'({wire})' in verilog or f'.{wire}' in verilog:
                used_wires.add(wire)
        
        unused_wires = wires - used_wires
        if unused_wires:
            self.log_warning(f"Potentially unused wires: {len(unused_wires)}")
            if len(unused_wires) <= 5:
                for wire in unused_wires:
                    self.log_warning(f"  - {wire}")
        
        # Check root clock connection
        if 'assign net_' in verilog and 'clk' in verilog:
            self.log_success("Root clock assignment found")
        else:
            self.log_warning("Root clock assignment may be missing")
    
    def _validate_eco(self):
        """Section 4: Validate ECO integration"""
        
        # 4.1 Conb cell
        conb_slot = self.placement_data.get('conb_slot')
        if conb_slot:
            self.log_success(f"Conb cell found: {conb_slot}")
            
            # Check conb is in Verilog
            if f'sky130_fd_sc_hd__conb_1' in self.verilog_content:
                self.log_success("Conb cell instantiated in Verilog")
            else:
                self.log_error("Conb cell not found in Verilog")
        else:
            self.log_info("No conb cell (may be OK if no unused inputs)")
        
        # 4.2 Unused inputs
        # This is harder to validate without parsing the full netlist
        # We'll check if tie_low is used
        if 'tie_low' in self.verilog_content:
            tie_low_count = self.verilog_content.count('tie_low')
            if tie_low_count > 1:  # Declaration + usage
                self.log_success(f"Tie-low signal used ({tie_low_count} occurrences)")
            else:
                self.log_warning("Tie-low signal declared but may not be used")
        else:
            self.log_info("No tie-low signal (no unused inputs to tie off)")
    
    def _validate_visualization(self):
        """Section 5: Validate visualization"""
        
        cts_viz_file = self.build_dir / f'{self.design_name}_cts_tree.png'
        if cts_viz_file.exists():
            file_size = cts_viz_file.stat().st_size
            if file_size > 1000:  # At least 1KB
                self.log_success(f"CTS visualization exists: {cts_viz_file} ({file_size/1024:.1f} KB)")
            else:
                self.log_warning(f"CTS visualization file is very small: {file_size} bytes")
        else:
            self.log_warning(f"CTS visualization not found: {cts_viz_file}")
        
        # Check tree structure is saved for visualization
        cts_tree = self.placement_data.get('cts_tree', {})
        if cts_tree.get('tree'):
            self.log_success("Tree structure saved for visualization")
        else:
            self.log_warning("Tree structure not found in placement data")


def main():
    if len(sys.argv) < 2:
        print("Usage: python validate_cts.py <design_name>")
        print("Example: python validate_cts.py arith")
        sys.exit(1)
    
    design_name = sys.argv[1]
    validator = CTSValidator(design_name)
    
    success = validator.validate()
    
    sys.exit(0 if success else 1)


if __name__ == '__main__':
    main()

