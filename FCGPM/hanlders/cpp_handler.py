import os
import tree_sitter
import tree_sitter_cpp as ts_cpp
from tree_sitter import Language, Parser
import csv

CPP_LANGUAGE = Language(ts_cpp.language())
parser = Parser()
parser.language = CPP_LANGUAGE

global_symbol_table = []
all_cpp_files = []
project_directory = ""


def clean_path(file_path):
    abs_path = os.path.abspath(file_path)
    if project_directory in abs_path:
        relative_path = abs_path[len(project_directory):].lstrip(os.sep)
        return relative_path.replace('\\', '/')
    return file_path.replace('\\', '/')


def get_all_cpp_files():
    valid_extensions = ('.cpp', '.hpp', '.h', '.cxx', '.cc', '.hxx', '.hh')
    for root, _, files in os.walk(project_directory):
        for file in files:
            if file.endswith(valid_extensions):
                all_cpp_files.append(clean_path(os.path.join(root, file)))


def extract_class_name(node):
    if node.type == "class_specifier":
        name_node = node.child_by_field_name("name")
        return name_node.text.decode("utf-8") if name_node else "unknown"
    return None


def extract_function_definitions(node, file_path, class_name=None):
    if node.type == "class_specifier":
        class_name = extract_class_name(node)
    elif node.type in ["function_definition", "declaration"]:
        func_name_node = node.child_by_field_name("declarator")
        func_name = func_name_node.text.decode("utf-8") if func_name_node else "unknown"

        parameters_node = func_name_node.child_by_field_name("parameters") if func_name_node else None
        parameters = parameters_node.text.decode("utf-8") if parameters_node else "()"

        global_symbol_table.append({
            "file_path": clean_path(file_path),
            "class_name": class_name,
            "func_name": func_name,
            "parameters": parameters
        })

    for child in node.children:
        extract_function_definitions(child, file_path, class_name)


def parse_file_for_definitions(file_path):
    with open(file_path, 'r', encoding='utf-8') as f:
        source_code = f.read()

    tree = parser.parse(bytes(source_code, "utf8"))
    root_node = tree.root_node

    for node in root_node.children:
        extract_function_definitions(node, file_path)


def process_directory_for_definitions(directory):
    global project_directory
    project_directory = os.path.abspath(directory)
    get_all_cpp_files()
    valid_extensions = ('.cpp', '.hpp', '.h', '.cxx', '.cc', '.hxx', '.hh')
    for root, _, files in os.walk(directory):
        for file in files:
            if file.endswith(valid_extensions):
                full_path = os.path.join(root, file)
                parse_file_for_definitions(full_path)


def save_symbol_table_to_csv(csv_filename):
    with open(csv_filename, mode='w', newline='', encoding='utf-8') as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=["file_path", "class_name", "func_name", "parameters"])
        writer.writeheader()
        for entry in global_symbol_table:
            writer.writerow(entry)


def find_function_entry(class_name, function_name):
    for entry in global_symbol_table:
        if entry["class_name"] == class_name and entry["func_name"] == function_name:
            return entry
    return None


def extract_call_expressions(node, current_file_path, current_func_name, current_class_name, writer):
    if node.type == "call_expression":
        called_function_node = node.child_by_field_name("function")
        if called_function_node:
            called_function_name = called_function_node.text.decode("utf-8")
        else:
            called_function_name = "unknown"

        called_function_entry = find_function_entry(current_class_name, called_function_name)

        if called_function_entry:
            caller_info = f"{clean_path(current_file_path)}/{current_class_name}/{current_func_name}"
            callee_info = f"{called_function_entry['file_path']}/{called_function_entry['class_name']}/{called_function_entry['func_name']}"
            writer.writerow([caller_info, callee_info])

    for child in node.children:
        extract_call_expressions(child, current_file_path, current_func_name, current_class_name, writer)


def parse_file_for_calls(file_path, writer):
    with open(file_path, 'r', encoding='utf-8') as f:
        source_code = f.read()

    tree = parser.parse(bytes(source_code, "utf8"))
    root_node = tree.root_node

    class_name = None
    for node in root_node.children:
        if node.type == "class_specifier":
            class_name = extract_class_name(node)
        if node.type in ["function_definition", "declaration"]:
            func_name_node = node.child_by_field_name("declarator")
            func_name = func_name_node.text.decode("utf-8") if func_name_node else "unknown"
            extract_call_expressions(node, file_path, func_name, class_name, writer)


def process_directory_for_calls(directory, output_csv):
    with open(output_csv, mode='w', newline='', encoding='utf-8') as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(["CallerPath", "CalleePath"])

        valid_extensions = ('.cpp', '.hpp', '.h', '.cxx', '.cc', '.hxx', '.hh')
        for root, _, files in os.walk(directory):
            for file in files:
                if file.endswith(valid_extensions):
                    full_path = os.path.join(root, file)
                    parse_file_for_calls(full_path, writer)


def process_project(directory, symbol_table_csv, output_csv):
    process_directory_for_definitions(directory)
    save_symbol_table_to_csv(symbol_table_csv)
    process_directory_for_calls(directory, output_csv)


process_project('./previous_repo', 'symbol_table.csv', 'call_relationships.csv')
