import os
import tree_sitter
import tree_sitter_go as ts_go
from tree_sitter import Language, Parser
import csv

GO_LANGUAGE = Language(ts_go.language())
parser = Parser()
parser.language = GO_LANGUAGE

global_symbol_table = []


#save your path
def clean_path(file_path):
    return file_path.replace('\\', '/').replace('./previous_repo/', '')


def extract_package_name(root_node):
    for child in root_node.children:
        if child.type == "package_clause":
            for grandchild in child.children:
                if grandchild.type == "package_identifier":
                    return grandchild.text.decode("utf-8")
    return None


def extract_function_or_method_declaration(node, file_path, package_name):
    if node.type == "function_declaration" or node.type == "method_declaration":
        func_name_node = node.child_by_field_name("name")
        parameters_node = node.child_by_field_name("parameters")

        if func_name_node is not None:
            func_name = func_name_node.text.decode("utf-8")
        else:
            func_name = "unknown"

        if parameters_node is not None:
            parameters = parameters_node.text.decode("utf-8")
        else:
            parameters = "()"

        if node.type == "method_declaration":
            receiver_name_node = node.child_by_field_name("name")
            if receiver_name_node is not None:
                func_name = receiver_name_node.text.decode("utf-8")

        global_symbol_table.append({
            "file_path": clean_path(file_path),
            "package_name": package_name if package_name else "none",
            "func_name": func_name,
            "parameters": parameters
        })

    for child in node.children:
        extract_function_or_method_declaration(child, file_path, package_name)

def parse_file_for_definitions(file_path):
    with open(file_path, 'r', encoding='utf-8') as f:
        source_code = f.read()

    tree = parser.parse(bytes(source_code, "utf8"))
    root_node = tree.root_node

    package_name = extract_package_name(root_node)

    for node in root_node.children:
        extract_function_or_method_declaration(node, file_path, package_name)

def process_directory_for_definitions(directory):
    for root, dirs, files in os.walk(directory):
        for file in files:
            if file.endswith(".go"):
                full_path = os.path.join(root, file)
                parse_file_for_definitions(full_path)

def save_symbol_table_to_csv(csv_filename):
    with open(csv_filename, mode='w', newline='', encoding='utf-8') as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=["file_path", "package_name", "func_name", "parameters"])
        writer.writeheader()
        for entry in global_symbol_table:
            writer.writerow(entry)

def find_function_in_symbol_table(function_name, current_package_name):
    for entry in global_symbol_table:
        if entry['func_name'] == function_name and entry['package_name'] == current_package_name:
            return entry
    return None


def extract_call_expressions(node, current_file_path, current_func_name, current_func_params, current_package_name,
                             writer):
    if node.type == "call_expression":
        called_function_node = node.child_by_field_name("function")
        if called_function_node is not None:
            if called_function_node.type == "selector_expression":
                field_node = called_function_node.child_by_field_name("field")
                if field_node:
                    called_function_name = field_node.text.decode("utf-8")
                else:
                    called_function_name = "unknown"
            elif called_function_node.type == "identifier":
                called_function_name = called_function_node.text.decode("utf-8")
            else:
                called_function_name = "unknown"

            called_function_entry = find_function_in_symbol_table(called_function_name, current_package_name)
            if called_function_entry:
                caller_info = f"{clean_path(current_file_path)}/{current_func_name}{current_func_params}"
                callee_info = f"{called_function_entry['file_path']}/{called_function_entry['func_name']}{called_function_entry['parameters']}"
                writer.writerow([caller_info, callee_info])

    for child in node.children:
        extract_call_expressions(child, current_file_path, current_func_name, current_func_params, current_package_name, writer)


def extract_function_calls(node, file_path, package_name, writer):
    func_name_node = node.child_by_field_name("name")
    parameters_node = node.child_by_field_name("parameters")

    if func_name_node is not None:
        func_name = func_name_node.text.decode("utf-8")
    else:
        func_name = "unknown"

    if parameters_node is not None:
        parameters = parameters_node.text.decode("utf-8")
    else:
        parameters = "()"

    extract_call_expressions(node, file_path, func_name, parameters, package_name, writer)


def process_function_calls_in_node(node, current_file_path, package_name, writer):
    if node.type == "call_expression":
        extract_call_expressions(node, current_file_path, '', '', package_name, writer)

    for child in node.children:
        process_function_calls_in_node(child, current_file_path, package_name, writer)


def parse_file_for_calls(file_path, writer):
    with open(file_path, 'r', encoding='utf-8') as f:
        source_code = f.read()

    tree = parser.parse(bytes(source_code, "utf8"))
    root_node = tree.root_node
    package_name = extract_package_name(root_node)

    for node in root_node.children:
        if node.type == "function_declaration" or node.type == "method_declaration":
            extract_function_calls(node, file_path, package_name, writer)
        else:
            process_function_calls_in_node(node, file_path, package_name, writer)

def process_directory_for_calls(directory, output_csv):
    with open(output_csv, mode='w', newline='', encoding='utf-8') as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(["CallerPath", "CalleePath"])

        for root, dirs, files in os.walk(directory):
            for file in files:
                if file.endswith(".go"):
                    full_path = os.path.join(root, file)
                    parse_file_for_calls(full_path, writer)

def process_project(directory, symbol_table_csv, output_csv):
    process_directory_for_definitions(directory)
    save_symbol_table_to_csv(symbol_table_csv)
    process_directory_for_calls(directory, output_csv)


#process in your save path!
process_project('./previous_repo', 'symbol_table.csv', 'call_relationships.csv')