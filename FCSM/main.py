import os
import pandas as pd
from utils import read_excel, get_github_commit_data, should_ignore_file
from handlers.go_handler import GoHandler
from handlers.c_handler import CHandler
from handlers.java_handler import JavaHandler
from handlers.cpp_handler import CppHandler
from handlers.php_handler import PhpHandler
from handlers.python_handler import PythonHandler
from handlers.ruby_handler import RubyHandler

def get_handler_for_extension(extension):
    if extension == ".go":
        return GoHandler()
    elif extension == ".c" or extension == ".h":
        return CHandler()
    elif extension == ".java":
        return JavaHandler()
    elif extension == ".cpp" or extension == ".cc" or extension == ".cxx" or extension == ".h" or extension == ".hpp":
        return CppHandler()
    elif extension == ".php":
        return PhpHandler()
    elif extension == ".py" or extension == ".pyx":
        return PythonHandler()
    elif extension == ".rb":
        return RubyHandler()
    else:
        print(f"Unknown file extension: {extension}. Skipping file.")
        return None

def process_file(file_path_before, file_path_after, repo_path):
    extension = os.path.splitext(file_path_before)[1]
    handler = get_handler_for_extension(extension)
    if handler is None:
        return [], []

    print(f"Processing {file_path_before} and {file_path_after} with {handler.__class__.__name__}")


    source_code_before = read_file(file_path_before)
    funcs_before = handler.extract_functions(source_code_before)


    if not os.path.exists(file_path_after):
        print(f"After file does not exist, considering all functions as deleted.")
        modified_funcs = [f"{file_path_before}/{sig}" for sig in funcs_before.keys()]
        return modified_funcs, []

    source_code_after = read_file(file_path_after)
    funcs_after = handler.extract_functions(source_code_after)

    modified_funcs = []
    modified_called_funcs = set()


    for func_signature, func_data in funcs_before.items():
        if func_signature not in funcs_after:

            modified_funcs.append(f"{file_path_before}/{func_signature}")
            print(f"Deleted function: {file_path_before}/{func_signature}")
        else:

            if handler.compare_functions({func_signature: func_data}, {func_signature: funcs_after[func_signature]}):
                full_function_path = f"{file_path_before}/{func_signature}"
                modified_funcs.append(full_function_path)
                print(f"Modified function: {full_function_path}")


                func_node_before = funcs_before.get(func_signature, {}).get("node")
                func_node_after = funcs_after.get(func_signature, {}).get("node")

                if func_node_before and func_node_after:
                    called_funcs_before = handler.find_called_functions(func_node_before)
                    called_funcs_after = handler.find_called_functions(func_node_after)

                    for called_func_before in called_funcs_before:
                        if called_func_before not in called_funcs_after:
                            implementations = handler.find_function_implementation(repo_path, called_func_before)
                            if implementations:
                                for filepath, func_signature, _ in implementations:
                                    unique_signature = f"{filepath}/{func_signature}"
                                    modified_called_funcs.add(unique_signature.strip())
                            else:
                                print(f"Function {called_func_before} implementation not found in the repository.")

                        else:
                            index = called_funcs_after.index(called_func_before)
                            if called_func_before != called_funcs_after[index]:
                                implementations = handler.find_function_implementation(repo_path, called_funcs_after[index])
                                if implementations:
                                    for filepath, func_signature, _ in implementations:
                                        unique_signature = f"{filepath}/{func_signature}"
                                        modified_called_funcs.add(unique_signature.strip())
                                else:
                                    print(f"Function {called_funcs_after[index]} implementation not found in the repository.")

    return modified_funcs, list(modified_called_funcs)

def read_file(file_path):
    print(f"Reading file: {file_path}")
    with open(file_path, 'r', encoding='utf-8') as f:
        return f.read()

def find_matching_folder(base_dir, cve_id, commit_sha):
    print(f"Looking for matching folder in {base_dir} for {cve_id}_{commit_sha}")
    for folder_name in os.listdir(base_dir):
        if folder_name.endswith(f"{cve_id}_{commit_sha}"):
            print(f"Matching folder found: {folder_name}")
            return os.path.join(base_dir, folder_name)
    print(f"No matching folder found for {cve_id}_{commit_sha}")
    return None

def main(excel_file, row_numbers):
    df = read_excel(excel_file)
    base_dir = "your repo"

    row_numbers = [row - 1 for row in row_numbers]

    for index in row_numbers:
        try:
            row = df.iloc[index]
            if row.isnull().all():
                print(f"Skipping empty row {index + 1}")
                continue

            cve_id = row['id']
            link = row['link']

            print(f"\nProcessing row {index + 1}: CVE_ID={cve_id}, Link={link}")

            parts = link.split('/')
            repo_owner = parts[3]
            repo_name = parts[4]
            commit_sha = parts[6]

            api_url = f"https://api.github.com/repos/{repo_owner}/{repo_name}/commits/{commit_sha}"
            commit_data = get_github_commit_data(api_url)
            if not commit_data:
                continue

            matching_folder = find_matching_folder(base_dir, cve_id, commit_sha)
            if not matching_folder:
                continue

            files = commit_data.get('files', [])
            all_modified_funcs = []
            all_modified_called_funcs = []

            for file_info in files:
                filename = file_info['filename']
                status = file_info['status']

                filepath = os.path.join(matching_folder, "current_repo", filename)

                if should_ignore_file(filename, filepath):
                    print(f"Ignoring file: {filename}")
                    continue

                print(f"\nProcessing file: {filename}, Status: {status}")

                file_path_before = os.path.join(matching_folder, "previous_repo", filename)
                file_path_after = os.path.join(matching_folder, "current_repo", filename)

                if status in ['modified', 'removed', 'renamed']:
                    modified_funcs, modified_called_funcs = process_file(
                        file_path_before, file_path_after, os.path.join(matching_folder, "previous_repo")
                    )


                    modified_funcs = [func.replace(f"{matching_folder}\\previous_repo\\", "") for func in modified_funcs]
                    modified_called_funcs = [func.replace(f"{matching_folder}\\previous_repo\\", "") for func in modified_called_funcs]

                    all_modified_funcs.extend(modified_funcs)
                    all_modified_called_funcs.extend(modified_called_funcs)


            final_report = "Modified Functions:\n"
            final_report += "\n".join([f"  {i+1}. {func}" for i, func in enumerate(all_modified_funcs)]) + "\n"
            final_report += "Modified Called Functions:\n"
            final_report += "\n".join([f"  {i+1}. {func}" for i, func in enumerate(set(all_modified_called_funcs))]) + "\n"

            df.at[index, 'candidate'] = final_report

            df.to_excel(excel_file, index=False)

        except Exception as e:
            print(f"Error processing row {index + 1}: {e}")
            continue

    df.to_excel(excel_file, index=False)


if __name__ == "__main__":
    excel_file_path = 'your excel for commit link'
    rows_to_process = [1]  #process line number

    main(excel_file_path, rows_to_process)
