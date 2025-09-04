import os
import tree_sitter
import tree_sitter_c as ts_c
from tree_sitter import Language, Parser
import csv
import re

C_LANGUAGE = Language(ts_c.language())
parser = Parser()
parser.language = C_LANGUAGE

global_symbol_table = []
all_c_files = []
project_directory = ""


def clean_path(file_path):
    abs_path = os.path.abspath(file_path)
    if project_directory in abs_path:
        relative_path = abs_path[len(project_directory):].lstrip(os.sep)
        return relative_path.replace('\\', '/')
    return file_path.replace('\\', '/')


def get_all_c_files():
    for root, _, files in os.walk(project_directory):
        for file in files:
            if file.endswith('.c') or file.endswith('.h'):
                all_c_files.append(clean_path(os.path.join(root, file)))


def find_included_file(include_path):
    for file in all_c_files:
        if file.endswith(include_path):
            return file
    return None


def extract_includes(node, current_file_path, reachable_files_set):
    for child in node.children:
        if child.type == "preproc_include":
            include_text = child.text.decode("utf-8")
            match = re.search(r'#include ["<](.*?)[">]', include_text)
            if match:
                included_file = find_included_file(match.group(1))
                if included_file:
                    reachable_files_set.add(clean_path(included_file))
    for child in node.children:
        extract_includes(child, current_file_path, reachable_files_set)


def extract_function_definitions(node, file_path, reachable_files_set):
    if node.type == "function_definition":
        declarator = node.child_by_field_name("declarator")
        func_name_node = declarator.child_by_field_name("declarator") if declarator else None
        func_name = func_name_node.text.decode("utf-8") if func_name_node else "unknown"

        parameters_node = declarator.child_by_field_name("parameters") if declarator else None
        parameters = parameters_node.text.decode("utf-8") if parameters_node else "()"

        storage_class = node.child_by_field_name("storage_class_specifier")
        is_static = storage_class and storage_class.text.decode("utf-8") == "static"

        global_symbol_table.append({
            "file_path": clean_path(file_path),
            "func_name": func_name,
            "parameters": parameters,
            "is_static": is_static,
            "reachable_files": [clean_path(f) for f in reachable_files_set]
        })

    for child in node.children:
        extract_function_definitions(child, file_path, reachable_files_set)


def parse_file_for_definitions(file_path):
    with open(file_path, 'r', encoding='utf-8') as f:
        source_code = f.read()

    tree = parser.parse(bytes(source_code, "utf8"))
    root_node = tree.root_node

    reachable_files_set = set()
    extract_includes(root_node, file_path, reachable_files_set)
    for node in root_node.children:
        extract_function_definitions(node, file_path, reachable_files_set)


def process_directory_for_definitions(directory):
    global project_directory
    project_directory = os.path.abspath(directory)
    get_all_c_files()
    for root, _, files in os.walk(directory):
        for file in files:
            if file.endswith(".c"):
                full_path = os.path.join(root, file)
                parse_file_for_definitions(full_path)


def save_symbol_table_to_csv(csv_filename):
    with open(csv_filename, mode='w', newline='', encoding='utf-8') as csv_file:
        writer = csv.DictWriter(csv_file,
                                fieldnames=["file_path", "func_name", "parameters", "is_static", "reachable_files"])
        writer.writeheader()
        for entry in global_symbol_table:
            writer.writerow(entry)


def find_function_in_symbol_table(function_name, current_file_path, reachable_files_list):
    for entry in global_symbol_table:
        if entry['file_path'] == current_file_path and entry['func_name'] == function_name:
            return entry
    for entry in global_symbol_table:
        if entry['file_path'] in reachable_files_list and entry['func_name'] == function_name:
            return entry
    return None


def extract_call_expressions(node, current_file_path, current_func_name, current_func_params, reachable_files_list,
                             writer):
    if node.type == "call_expression":
        called_function_node = node.child_by_field_name("function")
        if called_function_node:
            called_function_name = called_function_node.text.decode("utf-8")
        else:
            called_function_name = "unknown"

        called_function_entry = find_function_in_symbol_table(called_function_name, clean_path(current_file_path),
                                                              reachable_files_list)
        if called_function_entry:
            caller_info = f"{clean_path(current_file_path)}/{current_func_name}{current_func_params}"
            callee_info = f"{called_function_entry['file_path']}/{called_function_entry['func_name']}{called_function_entry['parameters']}"
            writer.writerow([caller_info, callee_info])

    for child in node.children:
        extract_call_expressions(child, current_file_path, current_func_name, current_func_params, reachable_files_list,
                                 writer)


def parse_file_for_calls(file_path, writer):
    with open(file_path, 'r', encoding='utf-8') as f:
        source_code = f.read()

    tree = parser.parse(bytes(source_code, "utf8"))
    root_node = tree.root_node

    current_file_entry = next((e for e in global_symbol_table if e['file_path'] == clean_path(file_path)), None)
    reachable_files_list = current_file_entry['reachable_files'] if current_file_entry else []

    for node in root_node.children:
        if node.type == "function_definition":
            extract_call_expressions(node, file_path, "", "", reachable_files_list, writer)


def process_directory_for_calls(directory, output_csv):
    with open(output_csv, mode='w', newline='', encoding='utf-8') as csv_file:
        writer = csv.writer(csv_file)
        writer.writerow(["CallerPath", "CalleePath"])

        for root, _, files in os.walk(directory):
            for file in files:
                if file.endswith(".c"):
                    full_path = os.path.join(root, file)
                    parse_file_for_calls(full_path, writer)


def process_project(directory, symbol_table_csv, output_csv):
    process_directory_for_definitions(directory)
    save_symbol_table_to_csv(symbol_table_csv)
    process_directory_for_calls(directory, output_csv)


process_project('./previous_repo', 'symbol_table.csv', 'call_relationships.csv')
