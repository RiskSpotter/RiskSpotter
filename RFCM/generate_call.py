import os
import json
import pandas as pd

# Define irrelevant file suffixes and keywords
irrelevant_files = {
    "postfix": [".md", ".txt", ".docx", ".pdf", ".rst", ".changes", ".rdoc", ".mdown",
                ".command", ".out", ".err", ".stderr", ".stdout", ".test",
                ".jpg", ".png", ".svg", ".mp4", ".gif", ".exr",
                ".csv", ".rdf",
                ".ttf", ".otf", ".woff", ".woff2",
                ".mock", ".stub", ".fake",
                ".pptx", ".key",
                ".bak", ".zip", ".gz", ".rar",
                ".gitignore"],
    "name": ["changelog", "news", "changes", "version", "readme", "license", "authors", "todo", "history",
             "copying", "relnotes", "thanks", "notice", "whatsnew", "notes", "release_notes",
             "testlist", "testsuite", "test"]
}

# Define irrelevant path keywords
irrelevant_paths = ["note", "license", "test", "Test"]

def is_irrelevant_file(file_name):
    for postfix in irrelevant_files["postfix"]:
        if file_name.endswith(postfix):
            return True
    for keyword in irrelevant_files["name"]:
        if keyword in file_name.lower():
            return True
    return False

def is_irrelevant_path(file_path):
    for keyword in irrelevant_paths:
        if keyword.lower() in file_path.lower():
            return True
    return False

def get_cvss_vector_string(cve_id):
    year = cve_id.split('-')[1]
    nvd_json_path = f"nvdcve-1.1-{year}.json\\nvdcve-1.1-{year}.json"

    if not os.path.exists(nvd_json_path):
        print(f"NVD JSON file not found for year {year}")
        return None

    try:
        with open(nvd_json_path, "r", encoding="utf-8") as f:
            nvd_data = json.load(f)
    except Exception as e:
        print(f"Error reading NVD JSON file for year {year}: {e}")
        return None

    for item in nvd_data["CVE_Items"]:
        if item["cve"]["CVE_data_meta"]["ID"] == cve_id:
            # Prefer CVSS v3 if available
            if "baseMetricV3" in item["impact"]:
                return item["impact"]["baseMetricV3"]["cvssV3"]["vectorString"]
            elif "baseMetricV2" in item["impact"]:
                return item["impact"]["baseMetricV2"]["cvssV2"]["vectorString"]
            else:
                print(f"vectorString not found for {cve_id}")
                return None

    print(f"CVE {cve_id} not found in NVD JSON file for year {year}")
    return None

def generate_prompt_for_rows(excel_path):

    df = pd.read_excel(excel_path)
    row_numbers = range(1, 2000)

    for row_num in row_numbers:
        try:
            index = row_num - 2
            if index < 0 or index >= len(df):
                print(f"Row {row_num} is out of bounds.")
                continue

            row = df.iloc[index]

            if row.isnull().all():
                print(f"Row {row_num} is empty. Skipping.")
                # Clear the contents of the row
                df.iloc[index] = ''
                continue

            cve_id = row['id']
            commit_sha = row['link'].split('/')[-1]
            folder_name_part = f"{cve_id}_{commit_sha}"
            parent_folder = "your path here"
            folder_name = None

            for folder in os.listdir(parent_folder):
                if folder.endswith(folder_name_part):
                    folder_name = os.path.join(parent_folder, folder)
                    break

            if folder_name is None or not os.path.exists(folder_name):
                print(f"Folder not found for {folder_name_part}")
                df.iloc[index] = ''
                continue
            prefix = f"{row_num - 1:04d}"
            dot_file = None
            for f in os.listdir(folder_name):
                if f.startswith(prefix) and f.endswith('.dot'):
                    dot_file = os.path.join(folder_name, f)
                    break

            if dot_file is None or not os.path.exists(dot_file):
                print(f"No .dot file found for {folder_name}. Clearing row {row_num} in Excel.")
                df.iloc[index] = ''
                continue

            with open(dot_file, 'r', encoding='utf-8') as df_file:
                dot_content = df_file.read()

            info_json_path = os.path.join(folder_name, "info.json")

            if not os.path.exists(info_json_path):
                print(f"info.json not found for {folder_name}")
                # Clear the contents of the row
                df.iloc[index] = ''
                continue

            with open(info_json_path, "r") as f:
                info_data = json.load(f)

            candidate_list_str = row.get('newcandidate', '')
            if pd.isnull(candidate_list_str):
                candidate_list = []
            else:
                candidate_list = [s.strip() for s in str(candidate_list_str).split(',')]

            script_dir = os.path.dirname(os.path.abspath(__file__))
            row_json_path = os.path.join(script_dir, "previous_repo", f"{row_num - 1}.json")

            candidate_implementation = {}
            if os.path.exists(row_json_path):
                try:
                    with open(row_json_path, "r", encoding="utf-8") as jf:
                        candidate_implementation = json.load(jf)
                except Exception as e:
                    print(f"Error reading {row_json_path}: {e}")
            else:
                print(f"No candidate implementation file for row {row_num}")

            files_info = []
            for file in info_data["Files"]:
                file_path = file["filename"]  # Full path
                file_name = os.path.basename(file_path)  # Extract the filename
                if not is_irrelevant_file(file_name) and not is_irrelevant_path(file_path) and "patch" in file:
                    files_info.append({"filename": file_name, "patch": file["patch"]})

            references_info = {}
            for key, ref in info_data["References"].items():
                if key.startswith("#") and "title" in ref and "body" in ref:
                    references_info[key] = {
                        "title": ref["title"],
                        "body": ref["body"]
                    }

            cvss_vector_string = get_cvss_vector_string(cve_id)

            prompt_content = {
                "role": "You are a security expert with the knowledge of NVD (National Vulnerability Database) and CVE (Common Vulnerabilities and Exposures), proficient in program analysis and vulnerabilities detection.",
                "task": "Identify and explain risky functions in the 'before' code snippets of the provided commit patch, following the given rules. To complete this task, analyze the commit patch and consider the following information such as CVE details, commit information, and other relevant references.",
                "information": {
                    "CVE": {
                        "CVE_ID": info_data["CVE_ID"],
                        "CVE_Description": info_data["Description"],
                        "CVE_CVSS": cvss_vector_string,
                        "CWE_IDs": info_data["CWE_IDs"]
                    },
                    "Commit": {
                        "message": info_data["Commit_Message"],
                        "files": files_info
                    },
                    "Candidate List": candidate_list,
                    "Candidate Implementation": candidate_implementation,
                    "Function Call Graph": dot_content,
                    "References": references_info
                },
                "rules": {
                    "1": "With regard to the consideration of software supply chain security, the concept of a risky function refers to functions associated with vulnerabilities that could be exploited by attackers, or they may contribute to system instability if not handled correctly.",
                    "2": "Strictly exclude any function that does not contain lines with '+' or '-' tags from being marked as a risky function. Functions not directly modified should not be considered risky.",
                    "3": "A vulnerable function mentioned in the CVE description may not be equal to a risky function. A vulnerable function can be a risky function if it is modified in the patch.",
                    "4": "Strictly exclude all functions used for testing because test functions are not part of the production code and should not be considered risky.",
                    "5": "If the Candidate List is not empty, the generated risky function must be chosen from it.",
                    "6": "Please output the risky function, and provide a detailed explanation for each identified function. Just output these two things! Output format: 'Risky function:\n 1.[file_name]/[function_name]\n 2.[file_name]/[function_name]\n...\n Explanation:...'"
                }
            }

            prompt_json_path = os.path.join(folder_name, "prompt_para_newcandidate.json")
            with open(prompt_json_path, "w", encoding='utf-8') as f:
                json.dump(prompt_content, f, indent=4)

            print(f"Generated prompt_para.json for row {row_num}.")

        except Exception as e:
            print(f"An error occurred while processing row {row_num}: {e}")
            df.iloc[index] = ''
            continue

    df.to_excel(excel_path, index=False)
    print("Updated Excel file saved.")


excel_path = "your input path"

generate_prompt_for_rows(excel_path)
