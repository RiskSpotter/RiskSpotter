import networkx as nx
import pygraphviz as pgv
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from networkx.drawing.nx_agraph import read_dot, write_dot, graphviz_layout
import os


def save_graph(G, filename):
    plt.figure(figsize=(8, 8))
    pos = graphviz_layout(G, prog="dot")
    nx.draw(G, pos, with_labels=True, node_color="lightblue", edge_color="gray", node_size=2000, font_size=10)
    plt.savefig(filename)
    plt.close()


def prune_redundant_edges(input_dot, output_dot, initial_png, optimized_png):
    G = nx.Graph(nx.nx_agraph.read_dot(input_dot))
    save_graph(G, initial_png)
    original_components = list(nx.connected_components(G))

    for u, v in list(G.edges()):
        G.remove_edge(u, v)
        new_components = list(nx.connected_components(G))

        if new_components != original_components:
            G.add_edge(u, v)

    write_dot(G, output_dot)

    save_graph(G, optimized_png)


def convert_to_undirected(input_dot, output_dot):
    G = nx.DiGraph(nx.nx_agraph.read_dot(input_dot))
    UG = G.to_undirected()
    write_dot(UG, output_dot)


def process_files(input_folder, output_folder):
    if not os.path.exists(output_folder):
        os.makedirs(output_folder)

    for filename in os.listdir(input_folder):
        if filename.endswith(".dot"):
            input_path = os.path.join(input_folder, filename)
            base_name = os.path.splitext(filename)[0]
            undirected_path = os.path.join(output_folder, base_name + "_undirected.dot")
            optimized_path = os.path.join(output_folder, base_name + "_optimized.dot")
            initial_png = os.path.join(output_folder, base_name + "_initial.png")
            optimized_png = os.path.join(output_folder, base_name + "_optimized.png")

            print(f"Processing {filename}...")
            convert_to_undirected(input_path, undirected_path)
            prune_redundant_edges(undirected_path, optimized_path, initial_png, optimized_png)
            print(f"Completed {filename}, results saved in {output_folder}")

def main():
    input_folder = "input_graphs"
    output_folder = "output_graphs"

    process_files(input_folder, output_folder)
    print("All files processed!")

if __name__ == "__main__":
    main()
