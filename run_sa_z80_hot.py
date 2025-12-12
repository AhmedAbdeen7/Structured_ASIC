#!/usr/bin/env python3
"""
Hot simulated annealing for z80 to spread placement and reduce congestion.
"""

import sys
import json
from pathlib import Path

# Add paths
parent_dir = Path(__file__).parent
sys.path.insert(0, str(parent_dir))
sys.path.insert(0, str(parent_dir / "src"))

from simulated_annealing import simulated_annealing, normalize_nets_to_tuples, wire_length
import placer
from parse_design import parse_design, build_nets_by_cell


def load_yaml(file_path):
    import yaml
    with open(file_path, "r") as f:
        return yaml.safe_load(f)


def main():
    design_name = "z80"
    build_dir = Path("build") / design_name

    print("=" * 80)
    print(f"HOT Simulated Annealing for {design_name}")
    print("Goal: Spread cells aggressively to ease routing congestion")
    print("=" * 80)

    # Run placer to get initial placement
    print("\nStep 1: Running placer to get initial placement...")
    sys.argv = ["placer.py", design_name]
    placer.main()

    placement_file = build_dir / f"{design_name}_placement.map"
    with open(placement_file) as f:
        data = json.load(f)
        placement_map = data["placement"]
    print(f"  Loaded {len(placement_map)} placed cells")

    # Parse design netlist
    print("\nStep 2: Parsing design netlist...")
    design_file = Path("designs") / f"{design_name}_mapped.json"
    logical_db, _ = parse_design(str(design_file))
    nets_by_cell = build_nets_by_cell(logical_db)
    nets_by_cell = normalize_nets_to_tuples(nets_by_cell)
    cell_types = {name: cell.cell_type for name, cell in logical_db.cells.items()}
    print(f"  Built connectivity for {len(logical_db.cells)} cells")

    # Fabric constraints
    print("\nStep 3: Loading fabric constraints...")
    fabric_file = parent_dir / "fabric" / "fabric.yaml"
    fabric_cells_file = parent_dir / "fabric" / "fabric_cells.yaml"
    fabric_data = load_yaml(fabric_file)
    fabric_cells_data = load_yaml(fabric_cells_file)
    slots_df_by_type = placer.load_fabric_slots_dataframe(fabric_cells_data, fabric_data)

    slots_by_type = {ctype: df.to_dict("records") for ctype, df in slots_df_by_type.items()}
    valid_types_by_position = {}
    for ctype, slots in slots_by_type.items():
        for slot in slots:
            pos = (slot["x"], slot["y"])
            valid_types_by_position.setdefault(pos, set()).add(ctype)
    print(f"  Loaded {len(valid_types_by_position)} slot positions")

    # Prepare placement dict
    placement = {name: (info["x"], info["y"]) for name, info in placement_map.items()}

    # Initial HPWL
    initial_hpwl = wire_length(placement, nets_by_cell)
    print(f"\nInitial HPWL: {initial_hpwl:,.2f} um ({initial_hpwl/1000:.2f} mm)")

    print("\nStep 4: Running HOT simulated annealing...")
    print("  Parameters:")
    print("    T_initial: 50,000,000 (extreme hot for maximum spreading)")
    print("    T_final:   0.001")
    print("    alpha:     0.99")
    print("    This will take ~15-20 minutes...\n")

    optimized = simulated_annealing(
        placement=placement,
        nets_by_cell=nets_by_cell,
        valid_types_by_position=valid_types_by_position,
        cell_types=cell_types,
        T_initial=50_000_000,  # extreme-hot for maximum spreading
        T_final=0.001,
        alpha=0.99,
        P_refine=0.7,
        P_explore=0.3,
        verbose=True,
    )

    final_hpwl = wire_length(optimized, nets_by_cell)
    improvement = 100 * (initial_hpwl - final_hpwl) / initial_hpwl

    print("\n" + "=" * 80)
    print("SA Optimization Results:")
    print("=" * 80)
    print(f"  Initial HPWL: {initial_hpwl:>15,.2f} um  ({initial_hpwl/1000:>7.2f} mm)")
    print(f"  Final HPWL:   {final_hpwl:>15,.2f} um  ({final_hpwl/1000:>7.2f} mm)")
    print(f"  Improvement:  {improvement:>14.2f}%")
    print(f"  Wire saved:   {initial_hpwl - final_hpwl:>15,.2f} um")
    print("=" * 80 + "\n")

    # Map back to slot names
    pos_to_slot = {}
    for ctype, slots in slots_by_type.items():
        for slot in slots:
            pos = (slot["x"], slot["y"])
            pos_to_slot[pos] = slot["name"]

    optimized_map = {}
    for cell_name, (x, y) in optimized.items():
        slot_name = pos_to_slot.get((x, y), f"UNKNOWN_at_{x}_{y}")
        optimized_map[cell_name] = {
            "x": x,
            "y": y,
            "cell_type": cell_types.get(cell_name, "UNKNOWN"),
            "slot_name": slot_name,
        }

    output_file = build_dir / f"{design_name}_simulated_annealing_placement.json"
    with open(output_file, "w") as f:
        json.dump(optimized_map, f, indent=2)

    print(f"Saved optimized placement to: {output_file}")
    print("\nHOT SA complete.")


if __name__ == "__main__":
    main()

