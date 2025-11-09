#!/usr/bin/env python3
"""Check pins in fabric_db.json"""
import json

with open('fabric_db.json', 'r') as f:
    data = json.load(f)

pins = data['pins']
print("="*60)
print("PINS IN FABRIC_DB.JSON")
print("="*60)
print(f"\nTotal pins: {len(pins['all'])}")
print(f"\nPins by side:")
for side in ['north', 'south', 'east', 'west']:
    print(f"  {side}: {len(pins['by_side'][side])} pins")

print("\n" + "="*60)
print("SAMPLE PINS")
print("="*60)

print("\nFirst 5 pins (all):")
for i, pin in enumerate(pins['all'][:5]):
    print(f"  {i+1}. {pin['name']}: {pin['side']}, {pin['direction']}, pos=({pin['position']['x_um']}, {pin['position']['y_um']})")

print("\nSample from each side:")
for side in ['north', 'south', 'east', 'west']:
    if pins['by_side'][side]:
        pin = pins['by_side'][side][0]
        print(f"  {side}: {pin['name']} - {pin['direction']} at ({pin['position']['x_um']}, {pin['position']['y_um']})")

print("\n" + "="*60)
print("PIN INFORMATION INCLUDED:")
print("="*60)
if pins['all']:
    sample_pin = pins['all'][0]
    print(f"Keys in each pin entry: {list(sample_pin.keys())}")
    print(f"\nSample pin details:")
    for key, value in sample_pin.items():
        print(f"  {key}: {value}")

