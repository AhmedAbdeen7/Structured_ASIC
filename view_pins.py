#!/usr/bin/env python3
"""Quick view of pins in fabric_db.json"""
import json

print("Loading fabric_db.json...")
with open('fabric_db.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

print("\n" + "="*70)
print("PINS ARE IN THE FILE!")
print("="*70)
print("\nLocation in JSON: data['pins']")
print(f"\nTotal pins found: {len(data['pins']['all'])}")
print("\nStructure:")
print("  data['pins']")
print("    -> 'all': List of all pins")
print("    -> 'by_side': Pins organized by side (north, south, east, west)")

print("\n" + "="*70)
print("FIRST 10 PINS:")
print("="*70)
for i, pin in enumerate(data['pins']['all'][:10], 1):
    print(f"\n{i}. {pin['name']}")
    print(f"   Side: {pin['side']}")
    print(f"   Direction: {pin['direction']}")
    print(f"   Layer: {pin['layer']}")
    print(f"   Position: ({pin['position']['x_um']}, {pin['position']['y_um']}) um")
    print(f"   Status: {pin['status']}")

print("\n" + "="*70)
print("PINS BY SIDE:")
print("="*70)
for side in ['north', 'south', 'east', 'west']:
    count = len(data['pins']['by_side'][side])
    print(f"  {side.upper()}: {count} pins")
    if count > 0:
        first = data['pins']['by_side'][side][0]
        print(f"    Example: {first['name']} ({first['direction']}) at ({first['position']['x_um']}, {first['position']['y_um']})")

print("\n" + "="*70)
print("TO VIEW IN YOUR EDITOR:")
print("="*70)
print("The pins section starts at line 4,938,249 in fabric_db.json")
print("Or search for: \"pins\": {")
print("\nThe structure is:")
print('  "pins": {')
print('    "all": [... 122 pins ...],')
print('    "by_side": {')
print('      "north": [...],')
print('      "south": [...],')
print('      "east": [...],')
print('      "west": [...]')
print('    }')
print('  }')

