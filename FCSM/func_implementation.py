import os
import json
import pandas as pd
from utils import read_excel, get_github_commit_data
from handlers.c_handler import CHandler
from handlers.cpp_handler import CppHandler
from handlers.go_handler import GoHandler
from handlers.java_handler import JavaHandler
from handlers.php_handler import PhpHandler
from handlers.python_handler import PythonHandler
from handlers.ruby_handler import RubyHandler

def get_handler_for_extension(extension):
    if extension == ".go":
        return GoHandler()
    elif extension in [".c", ".h"]:
        return CHandler()
    elif extension == ".java":
        return JavaHandler()
    elif extension in [".cpp", ".cc", ".cxx", ".hpp"]:
        return CppHandler()
    elif extension == ".php":
        return PhpHandler()
    elif extension in [".py", ".pyx"]:
        return PythonHandler()
    elif extension == ".rb":
        return RubyHandler()
    else:
        return None

def find_matching_folder(base_dir, cve_id, commit_sha):
    for folder_name in os.listdir(base_dir):
        if folder_name.endswith(f"{cve_id}_{commit_sha}"):
            return os.path.join(base_dir, folder_name)
    return None

def process_row(row_index, row, base_dir):

    cve_id = row["id"]
    link = row["link"]

    parts = link.split("/")
    repo_owner = parts[3]
    repo_name = parts[4]
    commit_sha = parts[6]

    matching_folder = find_matching_folder(base_dir, cve_id, commit_sha)
    if not matching_folder:
        print(f"No repo found for {cve_id}_{commit_sha}")
        return

    repo_path = os.path.join(matching_folder, "previous_repo")

    raw_text = str(row["functions"]).strip()
    if not raw_text:
        return

    func_entries = raw_text.split("\n")
    results = {}

    for entry in func_entries:
        try:
            entry = entry.split(".", 1)[-1].strip()

            filepath, func_sig = entry.split("/", 1)
            extension = os.path.splitext(filepath)[1]
            handler = get_handler_for_extension(extension)
            if not handler:
                print(f"Unsupported extension for {filepath}")
                continue

            func_name = func_sig.split("(")[0].strip()

            implementations = handler.find_function_implementation(repo_path, func_name)
            if implementations:
                results[func_name] = [
                    {"file": f, "signature": s, "code": c}
                    for f, s, c in implementations
                ]
            else:
                results[func_name] = []
        except Exception as e:
            print(f"Error processing entry {entry}: {e}")
            continue

    out_file = f"{row_index+1}.json"
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"Saved {out_file}")

def main(excel_file, row_numbers):
    df = read_excel(excel_file)
    base_dir = "your repo"

    for row_index in [i-1 for i in row_numbers]:
        row = df.iloc[row_index]
        process_row(row_index, row, base_dir)

if __name__ == "__main__":
    excel_file_path = "your excel for commit link"
    rows_to_process = [1]
    main(excel_file_path, rows_to_process)
