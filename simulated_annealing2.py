import random
import math

def schedule_temp(T, alpha): #alpha is the cooling rate
    return T * alpha

def wire_length(placement, nets): #calculating the HPWL after the swap
    total_wl = 0
    for net in nets:
        xs = [placement[cell][0] for cell in list(net)]
        ys = [placement[cell][1] for cell in list(net)]
        hpwl = max(xs) - min(xs) + max(ys) - min(ys)
        total_wl += hpwl
    return total_wl

def delta_wire_length(placement, nets_by_cell, cell1, cell2):  # Compute the change in total wire length (ΔWL) if cell1 and cell2 were swapped. (More efficient)
    delta = 0
    # Get all nets affected by either cell
    affected_nets = set(tuple(net) for net in (nets_by_cell[cell1] + nets_by_cell[cell2]))
    
    for net in affected_nets:
        # Current HPWL
        xs = [placement[c][0] for c in list(net)]
        ys = [placement[c][1] for c in list(net)]
        hpwl_before = max(xs) - min(xs) + max(ys) - min(ys)
        
        # HPWL if cell1 and cell2 were swapped
        xs_swapped = []
        ys_swapped = []
        for c in list(net):
            if c == cell1:
                xs_swapped.append(placement[cell2][0])
                ys_swapped.append(placement[cell2][1])
            elif c == cell2:
                xs_swapped.append(placement[cell1][0])
                ys_swapped.append(placement[cell1][1])
            else:
                xs_swapped.append(placement[c][0])
                ys_swapped.append(placement[c][1])
        
        hpwl_after = max(xs_swapped) - min(xs_swapped) + max(ys_swapped) - min(ys_swapped)
        
        delta += (hpwl_after - hpwl_before)
    
    return delta


def swap_cells(placement, cell1, cell2): #swap function
    placement[cell1], placement[cell2] = placement[cell2], placement[cell1]



def simulated_annealing(placement, nets_by_cell):
    temperature_intial = 100000
    temperature_final = -500 
    alpha=  0.95 #cooling factor
    moves_per_temp = 1 #number of moves per temperature reading
    cell_list = list(placement.keys())  # For random selection
    
    while (temperature_intial > temperature_final):
        for _ in range(moves_per_temp):
            cell1, cell2 = random.sample(cell_list, 2)
            wire_change = delta_wire_length(placement, nets_by_cell, cell1, cell2)
            
            if wire_change < 0: #Acceptance condition
                swap_cells(placement, cell1, cell2) 
            
            else: # Reject with probability (1 - exp(-ΔL / T))
                reject_prob = 1 - math.exp(-wire_change / temperature_intial)

        temperature_intial = schedule_temp(temperature_intial, alpha)
    
    return placement

#Assume that a random placement is delivered here
#Assume that the placement is a 2d array.
random_placement = {
    'A': (0, 0),
    'B': (5, 0),
    'C': (2, 3),
    'D': (6, 4)
}

# Example nets
nets_by_cell = {
    'A': [('A', 'B', 'C')],
    'B': [('A', 'B', 'C'), ('B', 'D')],
    'C': [('A', 'B', 'C')],
    'D': [('B', 'D')]
}

final_placement = simulated_annealing(random_placement, nets_by_cell)
print(final_placement)
