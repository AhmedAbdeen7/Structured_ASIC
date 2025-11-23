# Action Items & Missing Components

## ✅ Completed Components

1. **validator.py** - Design validation system ✅
2. **visualize.py** - Fabric layout visualization ✅
3. **placer.py** - Greedy placement algorithm ✅
4. **simulated_annealing.py** - SA optimization ✅
5. **run_sa_experiments.py** - SA knob experiments ✅
6. **plot_sa_experiments.py** - SA visualization ✅

## ⚠️ Missing Components (Required by PDF)

### 1. Placement Density Heatmap
**Required:** `build/{design}/{design}_density.png`

**What to implement:**
- Create a 2D heatmap showing cell density across the fabric
- Divide fabric into grid cells
- Count placed cells per grid cell
- Use color intensity to show density (hot = high density, cool = low density)
- Overlay on fabric layout or show as separate visualization

**Suggested approach:**
- Add function to `visualize.py` or create new `visualize_placement.py`
- Use matplotlib's `imshow` or `pcolormesh` for heatmap
- Grid resolution: ~50-100 cells per dimension
- Color map: 'hot' or 'viridis'

### 2. Net Length Histogram
**Required:** `build/{design}/{design}_net_length.png`

**What to implement:**
- Calculate HPWL for each net individually
- Create histogram showing distribution of net lengths
- X-axis: Net length (micrometers)
- Y-axis: Number of nets (frequency)
- Show statistics: mean, median, max net length

**Suggested approach:**
- Add function to calculate per-net HPWL
- Use matplotlib's `hist()` function
- Bins: 50-100 bins covering range from 0 to max net length
- Add vertical lines for mean/median
- Include text box with statistics

### 3. Integration with Makefile
**Required:** Makefile targets should generate these visualizations

**What to do:**
- Add `visualize` target or extend existing targets
- Ensure `make place DESIGN=6502` generates:
  - `build/6502/6502_density.png`
  - `build/6502/6502_net_length.png`
  - `build/6502/6502_placement.json`

## 📋 Implementation Checklist

### For Density Heatmap:
- [ ] Create function `plot_placement_density(placement, fabric_data, output_path)`
- [ ] Divide fabric into grid (e.g., 100x100 cells)
- [ ] Count cells per grid cell
- [ ] Generate heatmap using matplotlib
- [ ] Add colorbar with density scale
- [ ] Save to `build/{design}/{design}_density.png`

### For Net Length Histogram:
- [ ] Create function `plot_net_length_histogram(placement, nets_by_cell, output_path)`
- [ ] Calculate HPWL for each net
- [ ] Create histogram with appropriate bins
- [ ] Add statistics (mean, median, max)
- [ ] Add labels and title
- [ ] Save to `build/{design}/{design}_net_length.png`

### For Integration:
- [ ] Add visualization calls to `placer.py` main() or create separate script
- [ ] Update Makefile to include visualization targets
- [ ] Test with all designs (6502, aes_128, arith, z80)

## 📊 Slide Updates Needed

Once you implement the missing visualizations, update:

**Slide 11: Visualizations**
- Add actual screenshots/examples of:
  - `6502_density.png` (heatmap)
  - `6502_net_length.png` (histogram)
- Show actual results, not just descriptions

**Slide 13: Results Summary**
- Fill in actual HPWL values:
  - Initial HPWL (Greedy): [Run and measure]
  - Final HPWL (SA): [Run and measure]
  - Improvement: [Calculate]
  - Runtime: [Measure]

## 🎯 Priority Actions

1. **HIGH PRIORITY:** Implement density heatmap and net length histogram
   - These are explicitly required deliverables in Phase 2
   - Needed for Checkpoint 1 presentation

2. **MEDIUM PRIORITY:** Run SA experiments and collect actual results
   - Run `python run_sa_experiments.py 6502 --num-experiments 10`
   - Generate Pareto plot: `python plot_sa_experiments.py 6502`
   - Use actual results in slides

3. **LOW PRIORITY:** Polish visualizations
   - Ensure consistent styling
   - Add proper labels and legends
   - Make publication-quality figures

## 📝 Quick Implementation Guide

### Density Heatmap (Python pseudocode):
```python
import matplotlib.pyplot as plt
import numpy as np

def plot_placement_density(placement, fabric_data, output_path):
    # Get fabric bounds
    die_w, die_h = fabric_data['die_w'], fabric_data['die_h']
    
    # Create grid
    grid_size = 100
    grid_x = np.linspace(0, die_w, grid_size)
    grid_y = np.linspace(0, die_h, grid_size)
    
    # Count cells per grid cell
    density = np.zeros((grid_size, grid_size))
    for cell_name, pos in placement.items():
        x, y = pos['x'], pos['y']
        i = np.searchsorted(grid_x, x) - 1
        j = np.searchsorted(grid_y, y) - 1
        if 0 <= i < grid_size and 0 <= j < grid_size:
            density[j, i] += 1
    
    # Plot heatmap
    plt.figure(figsize=(12, 10))
    plt.imshow(density, extent=[0, die_w, 0, die_h], 
               origin='lower', cmap='hot', interpolation='bilinear')
    plt.colorbar(label='Cells per grid cell')
    plt.xlabel('X (μm)', fontsize=12)
    plt.ylabel('Y (μm)', fontsize=12)
    plt.title('Placement Density Heatmap', fontsize=14, fontweight='bold')
    plt.savefig(output_path, dpi=300, bbox_inches='tight')
    plt.close()
```

### Net Length Histogram (Python pseudocode):
```python
def plot_net_length_histogram(placement, nets_by_cell, output_path):
    # Calculate HPWL for each net
    net_lengths = []
    all_nets = set()
    
    for cell_nets in nets_by_cell.values():
        for net in cell_nets:
            all_nets.add(tuple(net))
    
    for net in all_nets:
        xs, ys = [], []
        for cell in net:
            if cell in placement:
                xs.append(placement[cell]['x'])
                ys.append(placement[cell]['y'])
        if xs and ys:
            hpwl = (max(xs) - min(xs)) + (max(ys) - min(ys))
            net_lengths.append(hpwl)
    
    # Plot histogram
    plt.figure(figsize=(10, 6))
    plt.hist(net_lengths, bins=50, edgecolor='black', alpha=0.7)
    plt.axvline(np.mean(net_lengths), color='r', linestyle='--', 
                label=f'Mean: {np.mean(net_lengths):.1f} μm')
    plt.axvline(np.median(net_lengths), color='g', linestyle='--', 
                label=f'Median: {np.median(net_lengths):.1f} μm')
    plt.xlabel('Net Length (HPWL, μm)', fontsize=12)
    plt.ylabel('Number of Nets', fontsize=12)
    plt.title('Net Length Distribution', fontsize=14, fontweight='bold')
    plt.legend()
    plt.grid(True, alpha=0.3)
    plt.savefig(output_path, dpi=300, bbox_inches='tight')
    plt.close()
```


