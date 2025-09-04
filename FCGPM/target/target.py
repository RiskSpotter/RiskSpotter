import os
import pandas as pd
import networkx as nx
import graphviz
import re
from itertools import combinations
from concurrent.futures import ThreadPoolExecutor


base_directory = "your save path"
csv_directory = os.path.join(base_directory, "csv")
newdot_directory = os.path.join(base_directory, "dot")
newpng_directory = os.path.join(base_directory, "png")


os.makedirs(newdot_directory, exist_ok=True)
os.makedirs(newpng_directory, exist_ok=True)

#your target, it means your candidate
target_df = pd.read_excel(os.path.join(base_directory, 'target.xlsx'))

def read_csv_to_graph(file_path):
    if not os.path.exists(file_path) or os.path.getsize(file_path) == 0:
        return None  
    df = pd.read_csv(file_path)
    graph = nx.DiGraph()
    for _, row in df.iterrows():
        caller = row['CallerPath']
        callee = row['CalleePath']
        graph.add_edge(caller, callee)
    return graph

def extract_modified_functions(target_string):
    match = re.search(r'Modified Functions:(.*?)Modified Called Functions:', target_string, re.DOTALL)
    if not match:
        return []
    functions_block = match.group(1)
    function_lines = re.findall(r'\d+\.\s+([^()]+)', functions_block)
    cleaned_function_paths = [func.strip() for func in function_lines]
    return cleaned_function_paths

def find_minimum_connecting_subgraph(graph, target_functions):
    undirected_graph = graph.to_undirected()
    connecting_nodes = set()
    found_paths = set()
    for source, target in combinations(target_functions, 2):
        if source in undirected_graph and target in undirected_graph:
            try:
                path = nx.shortest_path(undirected_graph, source=source, target=target)
                path_tuple = tuple(path)
                if path_tuple not in found_paths:
                    found_paths.add(path_tuple)
                    connecting_nodes.update(path)
            except nx.NetworkXNoPath:
                continue
    subgraph = graph.subgraph(connecting_nodes.union(target_functions)).copy()
    return subgraph

def match_target_with_graph(set_of_nodes, target_function_split):
    matched_node = None
    target_last_segment = target_function_split[-1].split('(')[0]
    for node in set_of_nodes:
        node_split = node.split('/')
        if all(segment in node_split for segment in target_function_split[:-1]):
            node_last_segment = node_split[-1].split('(')[0]
            if target_last_segment == node_last_segment:
                if matched_node:
                    return "multiple_matches"
                matched_node = node
    return matched_node or "no_match"

def visualize_dot(graph, target_functions, prefix, output_dir, with_params=False):
    dot = graphviz.Digraph()
    for node in graph.nodes:
        label_name = node if with_params else node.split('(')[0]  
        color = 'red' if node in target_functions else 'skyblue'
        dot.node(node, label=label_name, color=color, style='filled', fillcolor=color)
    for edge in graph.edges:
        dot.edge(edge[0], edge[1])

    if with_params:
        dot_file_path = os.path.join(output_dir, f'{prefix}_output_graph_with_params.dot')
        with open(dot_file_path, 'w') as f:
            f.write(dot.source)
        print(f"DOT file with parameters has been saved as '{dot_file_path}'.")
    else:
        try:
            dot.render(os.path.join(output_dir, f'{prefix}_output_graph'), format='png', cleanup=True)
            print(f"Graph {prefix} has been saved as '{os.path.join(output_dir, f'{prefix}_output_graph.png')}'.")
        except Exception as e:
            print(f"Error generating PNG graph: {e}")

def process_index(index, target_df):
    target_row = target_df.iloc[index - 1, 0] 
    if pd.isna(target_row):  
        print(f"Row {index} is empty, skipping.")
        return 'empty_row'

    prefix = f"{index:04d}"

    try:
        csv_file = next(f for f in os.listdir(csv_directory) if f.startswith(prefix) and f.endswith(".csv"))
        csv_file_path = os.path.join(csv_directory, csv_file)
    except StopIteration:
        print(f"No CSV found for prefix {prefix}, skipping.")
        return 'no_csv_or_folder'

    print(f"Processing {csv_file_path} for row {index}.")

    target_functions = extract_modified_functions(target_row)
    graph = read_csv_to_graph(csv_file_path)
    if graph is None:
        return 'csv_empty_or_not_found'

    graph_nodes_set = set(graph.nodes)
    matched_functions = []
    has_no_match = False
    has_multiple_matches = False

    for target_function in target_functions:
        target_function_split = target_function.split('/')
        match_result = match_target_with_graph(graph_nodes_set, target_function_split)

        if match_result == "no_match":
            has_no_match = True
        elif match_result == "multiple_matches":
            has_multiple_matches = True
        else:
            matched_functions.append(match_result)

    if has_no_match:
        return 'no_match'

    if has_multiple_matches:
        return 'multiple_matches'

    if len(matched_functions) != len(target_functions):
        return 'no_match'

    subgraph = find_minimum_connecting_subgraph(graph, matched_functions)
    subgraph.add_nodes_from(matched_functions)

    visualize_dot(subgraph, matched_functions, prefix, newdot_directory, with_params=True)
    visualize_dot(subgraph, matched_functions, prefix, newpng_directory, with_params=False)

    return 'success'

def process_targets():
    indices = range(1, len(target_df) + 1)
    max_workers = 8 
    counts = {
        'success': [],
        'no_match': [],
        'multiple_matches': [],
        'csv_empty_or_not_found': [],
        'empty_row': []
    }

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [executor.submit(process_index, index, target_df) for index in indices]

    for index, future in enumerate(futures, start=1):
        try:
            status = future.result()
            if status in counts:
                counts[status].append(index)
            else:
                print(f"Unknown status '{status}' returned for row {index}.")
        except Exception as e:
            print(f"Thread raised an exception for row {index}: {e}")

    print("Processing completed.")
    print(f"Success: {counts['success']}")
    print(f"No Match: {counts['no_match']}")
    print(f"Multiple Matches: {counts['multiple_matches']}")
    print(f"CSV Empty or Not Found: {counts['csv_empty_or_not_found']}")
    print(f"Empty Rows: {counts['empty_row']}")

if __name__ == "__main__":
    process_targets()
