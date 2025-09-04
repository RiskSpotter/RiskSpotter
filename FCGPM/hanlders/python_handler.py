import os
import tree_sitter
import tree_sitter_python as ts_python
from tree_sitter import Language, Parser
import csv

PYTHON_LANGUAGE = Language(ts_python.language())
parser = Parser()
parser.language = PYTHON_LANGUAGE

global_symbol_table = []

def clean_path(file_path):
    return file_path.replace('\\', '/').replace('./previous_repo/', '')

def extract_import_statements(node, current_file_path, reachable_classes_set):
    if node.type == "import_from_statement":
        module_node = node.child_by_field_name("module")
        names_node = node.child_by_field_name("names")
        if module_node and names_node:
            module_name = module_node.text.decode("utf-8")
            for child in names_node.children:
                if child.type == "dotted_name":
                    class_name = child.text.decode("utf-8")
                    reachable_classes_set.add(class_name)

    elif node.type == "import_statement":
        module_node = node.child_by_field_name("module")
        if module_node:
            module_name = module_node.text.decode("utf-8")
            reachable_classes_set.add(module_name)

    for child in node.children:
        extract_import_statements(child, current_file_path, reachable_classes_set)

def extract_function_definitions(node, file_path, reachable_classes_set, class_name=None):
    if node.type == "class_definition":
        class_name_node = node.child_by_field_name("name")
        new_class_name = class_name_node.text.decode("utf-8") if class_name_node else None
        body_node = node.child_by_field_name("body")
        if body_node:
            extract_function_definitions(body_node, file_path, reachable_classes_set, new_class_name)
    elif node.type == "function_definition":
        func_name_node = node.child_by_field_name("name")
        parameters_node = node.child_by_field_name("parameters")

        func_name = func_name_node.text.decode("utf-8") if func_name_node else "unknown"
        parameters = parameters_node.text.decode("utf-8") if parameters_node else "()"

        global_symbol_table.append({
            "file_path": clean_path(file_path),
            "class_name": class_name if class_name else "none",
            "func_name": func_name,
            "parameters": parameters,
            "reachable_classes": list(reachable_classes_set)
        })

    for child in node.children:
        extract_function_definitions(child, file_path, reachable_classes_set, class_name)

def parse_file_for_definitions(file_path):
    with open(file_path, 'r', encoding='utf-8') as f:
        source_code = f.read()

    tree = parser.parse(bytes(source_code, "utf8"))
    root_node = tree.root_node

    reachable_classes_set = set()
    extract_import_statements(root_node, file_path, reachable_classes_set)

    for node in root_node.children:
        extract_function_definitions(node, file_path, reachable_classes_set)

def process_directory_for_definitions(directory):
    for root, dirs, files in os.walk(directory):
        for file in files:
            if file.endswith(".py"):
                full_path = os.path.join(root, file)
                parse_file_for_definitions(full_path)

def save_symbol_table_to_csv(csv_filename):
    with open(csv_filename, mode='w', newline='', encoding='utf-8') as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=["file_path", "class_name", "func_name", "parameters", "reachable_classes"])
        writer.writeheader()
        for entry in global_symbol_table:
            writer.writerow(entry)

def find_function_in_symbol_table(function_name, current_class_name, reachable_classes_list):
    for entry in global_symbol_table:
        if entry['func_name'] == function_name and (entry['class_name'] == current_class_name or entry['class_name'] in reachable_classes_list):
            return entry
    return None

def extract_call_expressions(node, current_file_path, current_func_name, current_func_params, current_class_name, reachable_classes_list, writer):
    if node.type == "call":
        called_function_node = node.child_by_field_name("function")
        if called_function_node:
            if called_function_node.type == "attribute":
                object_node = called_function_node.child_by_field_name("object")
                field_node = called_function_node.child_by_field_name("attribute")
                if object_node and field_node:
                    object_name = object_node.text.decode("utf-8")
                    called_function_name = field_node.text.decode("utf-8")
                    called_function_entry = find_function_in_symbol_table(called_function_name, object_name, reachable_classes_list)
            else:
                called_function_name = called_function_node.text.decode("utf-8")
                called_function_entry = find_function_in_symbol_table(called_function_name, current_class_name, reachable_classes_list)
        else:
            called_function_name = "unknown"
            called_function_entry = None

        if called_function_entry:
            caller_info = f"{clean_path(current_file_path)}/{current_class_name}/{current_func_name}{current_func_params}"
            callee_info = f"{called_function_entry['file_path']}/{called_function_entry['class_name']}/{called_function_entry['func_name']}{called_function_entry['parameters']}"
            writer.writerow([caller_info, callee_info])

    for child in node.children:
        extract_call_expressions(child, current_file_path, current_func_name, current_func_params, current_class_name, reachable_classes_list, writer)

def extract_function_calls(node, file_path, class_name, reachable_classes_list, writer):
    func_name_node = node.child_by_field_name("name")
    parameters_node = node.child_by_field_name("parameters")

    func_name = func_name_node.text.decode("utf-8") if func_name_node else "unknown"
    parameters = parameters_node.text.decode("utf-8") if parameters_node else "()"

    extract_call_expressions(node, file_path, func_name, parameters, class_name, reachable_classes_list, writer)

def parse_file_for_calls(file_path, writer):
    with open(file_path, 'r', encoding='utf-8') as f:
        source_code = f.read()

    tree = parser.parse(bytes(source_code, 'utf8'))
    root_node = tree.root_node

    reachable_classes_set = set()
    extract_import_statements(root_node, file_path, reachable_classes_set)

    for node in root_node.children:
        if node.type == "function_definition":
            extract_function_calls(node, file_path, None, reachable_classes_set, writer)

def process_directory_for_calls(directory, output_csv):
    with open(output_csv, mode='w', newline='', encoding='utf-8') as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(["CallerPath", "CalleePath"])

        for root, dirs, files in os.walk(directory):
            for file in files:
                if file.endswith(".py"):
                    full_path = os.path.join(root, file)
                    parse_file_for_calls(full_path, writer)

def process_project(directory, symbol_table_csv, output_csv):
    process_directory_for_definitions(directory)
    save_symbol_table_to_csv(symbol_table_csv)
    process_directory_for_calls(directory, output_csv)

process_project('./previous_repo', 'symbol_table.csv', 'call_relationships.csv')
