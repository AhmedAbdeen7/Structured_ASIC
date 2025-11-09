#!/usr/bin/env python3
"""Show where pins are located in fabric_db.json"""
import json

with open('fabric_db.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

print("="*60)
print("PINS LOCATION IN FABRIC_DB.JSON")
print("="*60)
print("\nThe pins are located at: data['pins']")
print("\nStructure:")
print("  data['pins']")
print("    ├── 'all': List of all 122 pins")
print("    └── 'by_side': Pins organized by side")
print("        ├── 'north': 30 pins")
print("        ├── 'south': 32 pins")
print("        ├── 'east': 30 pins")
print("        └── 'west': 30 pins")

print("\n" + "="*60)
print("SAMPLE PINS FROM data['pins']['all']")
print("="*60)
for i, pin in enumerate(data['pins']['all'][:10]):
    print(f"\n{i+1}. {pin['name']}")
    print(f"   Side: {pin['side']}")
    print(f"   Direction: {pin['direction']}")
    print(f"   Layer: {pin['layer']}")
    print(f"   Position: ({pin['position']['x_um']}, {pin['position']['y_um']}) um")
    print(f"   Status: {pin['status']}")

print("\n" + "="*60)
print("TO ACCESS PINS IN YOUR CODE:")
print("="*60)
print("""
import json

with open('fabric_db.json', 'r') as f:
    fabric_db = json.load(f)

# All pins
all_pins = fabric_db['pins']['all']

# Pins by side
north_pins = fabric_db['pins']['by_side']['north']
south_pins = fabric_db['pins']['by_side']['south']
east_pins = fabric_db['pins']['by_side']['east']
west_pins = fabric_db['pins']['by_side']['west']

# Example: Get all input pins
input_pins = [p for p in all_pins if p['direction'] == 'INPUT']
""")

