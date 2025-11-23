import json
import os #used for path manipulation (correctly locating the design files)

class Cell: #represents a cell in the design
    def __init__(self, name, cell_type, connections=None):
        self.name = name
        self.cell_type = cell_type
        self.connections = connections if connections is not None else {}

    def __repr__(self):
        return f"Cell(name='{self.name}', type='{self.cell_type}')"

class Net: #represents a net (a wire) in the design
    def __init__(self, id):
        self.id = id
        self.driver = None  # (cell_name, output_port_name) for a cell's output, OR ('top_level', input_port_name) for a top-level input port
        self.loads = []     # List of (cell_name, input_port_name) for a cell's inputs, OR ('top_level', output_port_name) for a top-level output port

    def __repr__(self):
        return f"Net(id={self.id}, driver={self.driver}, loads={self.loads})"

class LogicalDb:
    def __init__(self):
        self.cells = {}  # {cell_name: Cell_object}
        self.nets = {}   # {net_id: Net_object}
        self.ports = {}  # {port_name: list of net_ids}

    def add_cell(self, cell):
        self.cells[cell.name] = cell

    def add_net(self, net):
        self.nets[net.id] = net

    def add_port(self, name, net_ids):
        self.ports[name] = net_ids

def parse_design(design_file_path):
    with open(design_file_path, 'r') as f:
        data = json.load(f) #load the design file

    logical_db = LogicalDb()
    netlist_graph = {} # Adjacency list representation: {net_id: [(cell_name, port_name)]}

    top_module = data['modules']['sasic_top']

    # Parse ports
    for port_name, port_info in top_module['ports'].items(): #iterate over the ports of the top module
        logical_db.add_port(port_name, port_info['bits']) #add the port to the logical database

    # Parse cells and build initial netlist_graph
    for cell_name, cell_info in top_module['cells'].items():
        cell_type = cell_info['type'] #get the type of the cell (like AND2, OR3 for example)
        connections = cell_info['connections'] #get the connections of the cell
        port_directions = cell_info['port_directions'] # Get port directions

        cell = Cell(name=cell_name, cell_type=cell_type, connections=connections) #create a new cell object
        logical_db.add_cell(cell) #add the cell to the logical database

        for port_name, net_ids in connections.items(): #iterate over the connections of the cell
            for net_id in net_ids: #iterate over the net_ids of the connections
                if net_id not in netlist_graph: #if the net_id is not in the netlist_graph, add it
                    netlist_graph[net_id] = [] #add the net_id to the netlist_graph
                netlist_graph[net_id].append((cell_name, port_name)) #add the cell_name and port_name to the netlist_graph

                if net_id not in logical_db.nets:
                    logical_db.add_net(Net(net_id)) #add the net to the logical database

                # Determine if port is driver or load
                direction = port_directions.get(port_name) #get the direction of the port
                if direction == "output":
                    if logical_db.nets[net_id].driver is not None: #if the net_id already has a driver, print a warning
                        print(f"Warning: Net {net_id} already has a driver: {logical_db.nets[net_id].driver}. New driver: ({cell_name}, {port_name})")
                    logical_db.nets[net_id].driver = (cell_name, port_name) #set the driver of the net to the cell_name and port_name
                elif direction == "input":
                    logical_db.nets[net_id].loads.append((cell_name, port_name)) #add the cell_name and port_name to the loads of the net

    # Handle top-level ports
    for port_name, port_info in top_module['ports'].items():
        direction = port_info['direction']
        net_ids = port_info['bits']
        for net_id in net_ids: #iterate over the net_ids of the ports
            if net_id not in netlist_graph: #if the net_id is not in the netlist_graph, add it
                netlist_graph[net_id] = [] #add the net_id to the netlist_graph
            netlist_graph[net_id].append(('top_level', port_name)) #add the top_level and port_name to the netlist_graph

            if net_id not in logical_db.nets: #if the net_id is not in the logical database, add it
                logical_db.add_net(Net(net_id)) #add the net to the logical database

            if direction == "input": # Top-level input is a driver for the net
                if logical_db.nets[net_id].driver is not None: #if the net_id already has a driver, print a warning
                    print(f"Warning: Net {net_id} already has a driver: {logical_db.nets[net_id].driver}. New driver: ('top_level', {port_name})")
                logical_db.nets[net_id].driver = ('top_level', port_name)
            elif direction == "output": # Top-level output is a load for the net
                logical_db.nets[net_id].loads.append(('top_level', port_name))


    return logical_db, netlist_graph


def get_cell_port_to_nets(cell_name, logical_db):
    """
    Get a dictionary mapping port_name to list of net_ids for a given cell.
    
    Args:
        cell_name: Name of the cell
        logical_db: LogicalDb object
    
    Returns:
        dict: {port_name: [net_ids]} - Maps each port to the net_ids it connects to
    """
    cell = logical_db.cells.get(cell_name)
    if not cell:
        return {}
    
    # cell.connections already has {port_name: [net_ids]}
    return cell.connections.copy()


def get_cell_output_port_to_nets(cell_name, logical_db):
    """
    Get a dictionary mapping OUTPUT port_name to list of net_ids for a given cell.
    Only returns output ports (ports that drive nets).
    
    Args:
        cell_name: Name of the cell
        logical_db: LogicalDb object
    
    Returns:
        dict: {port_name: [net_ids]} - Maps each OUTPUT port to the net_ids it drives
    """
    output_ports = {}
    
    # Iterate through all nets to find which ones this cell drives
    for net_id, net in logical_db.nets.items():
        if net.driver and net.driver[0] == cell_name:
            port_name = net.driver[1]
            if port_name not in output_ports:
                output_ports[port_name] = []
            output_ports[port_name].append(net_id)
    
    return output_ports


def get_cell_input_port_to_nets(cell_name, logical_db):
    """
    Get a dictionary mapping INPUT port_name to list of net_ids for a given cell.
    Only returns input ports (ports that receive nets).
    
    Args:
        cell_name: Name of the cell
        logical_db: LogicalDb object
    
    Returns:
        dict: {port_name: [net_ids]} - Maps each INPUT port to the net_ids it receives
    """
    input_ports = {}
    
    # Iterate through all nets to find which ones this cell receives
    for net_id, net in logical_db.nets.items():
        # Check all loads (input ports) of this net
        for load_cell_name, port_name in net.loads:
            if load_cell_name == cell_name:
                if port_name not in input_ports:
                    input_ports[port_name] = []
                input_ports[port_name].append(net_id)
    
    return input_ports
    # we need to perform BFS. Where, we start with net_id of inputs, and then we start inputting the things. 


def build_nets_by_cell(logical_db):
    """
    Build a dictionary mapping each cell to all nets it is connected to.
    Each net is represented as a list of cell names connected by that net.
    
    Args:
        logical_db: LogicalDb object containing cells and nets
    
    Returns:
        dict: {cell_name: [list of nets]} where each net is a list of cell names
              Example: {'cell1': [['cell1', 'cell2'], ['cell1', 'cell3', 'cell4']]}
    """
    nets_by_cell = {}
    
    # Initialize dictionary for all cells
    for cell_name in logical_db.cells.keys():
        nets_by_cell[cell_name] = []
    
    # Process each net
    for net_id, net in logical_db.nets.items():
        # Collect all cells connected to this net (excluding 'top_level')
        cells_in_net = []
        
        # Add driver cell if it's not a top-level port
        if net.driver and net.driver[0] != 'top_level':
            cells_in_net.append(net.driver[0])
        
        # Add load cells if they're not top-level ports
        for load_cell_name, _ in net.loads:
            if load_cell_name != 'top_level':
                if load_cell_name not in cells_in_net:
                    cells_in_net.append(load_cell_name)
        
        # Only process nets that have at least 2 cells (meaningful connections)
        if len(cells_in_net) >= 2:
            # Add this net to each cell's list
            for cell_name in cells_in_net:
                if cell_name in nets_by_cell:
                    nets_by_cell[cell_name].append(cells_in_net)
    
    return nets_by_cell


#Below is the main function that parses the design and prints the results
if __name__ == '__main__':
    design_names = ["6502", "aes_128", "arith", "z80"]

    for design_name in design_names:
        print(f"\n=== Parsing Design: {design_name} ===")
        design_file = os.path.join(os.path.dirname(__file__), 'designs', f'{design_name}_mapped.json')

        if not os.path.exists(design_file):
            print(f"Error: Design file not found at {design_file}")
            continue

        logical_db, netlist_graph = parse_design(design_file)

        print("Logical DB Cells:") 
        for cell_name, cell in logical_db.cells.items():
            print(f"  {cell.name}: {cell.cell_type}")

        print("\nLogical DB Nets:")
        for net_id, net in logical_db.nets.items():
            print(f"  Net {net.id}: Driver={net.driver}, Loads={net.loads}")

        print("\nNetlist Graph (showing all nets with connections):") # Updated description
        nets_with_connections_printed = 0
        for net_id, connections in netlist_graph.items():
            if connections: # Only print if there are actual connections
                print(f"  Net {net_id}: {connections}")
                nets_with_connections_printed += 1
        if nets_with_connections_printed == 0:
            print("  No connections found.")
        
        # Test the new helper functions
        print("\n=== Testing Helper Functions ===")
        if logical_db.cells:
            # Get first cell as example
            first_cell_name = list(logical_db.cells.keys())[0]
            print(f"\nExample cell: {first_cell_name}")
            
            # Test get_cell_port_to_nets (all ports)
            all_ports = get_cell_port_to_nets(first_cell_name, logical_db)
            print(f"  All ports -> nets: {all_ports}")
            
            # Test get_cell_output_port_to_nets (output ports only)
            output_ports = get_cell_output_port_to_nets(first_cell_name, logical_db)
            print(f"  Output ports -> nets: {output_ports}")
            
            # Test get_cell_input_port_to_nets (input ports only)
            input_ports = get_cell_input_port_to_nets(first_cell_name, logical_db)
            print(f"  Input ports -> nets: {input_ports}")