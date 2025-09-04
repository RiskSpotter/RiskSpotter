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
    """Check if a file is irrelevant based on its name or suffix"""
    for postfix in irrelevant_files["postfix"]:
        if file_name.endswith(postfix):
            return True
    for keyword in irrelevant_files["name"]:
        if keyword in file_name.lower():
            return True
    return False

def is_irrelevant_path(file_path):
    """Check if a file path contains irrelevant keywords"""
    for keyword in irrelevant_paths:
        if keyword.lower() in file_path.lower():
            return True
    return False

def get_cvss_vector_string(cve_id):
    """Retrieve the latest CVSS vectorString for a given CVE ID"""
    year = cve_id.split('-')[1]
    #nvd path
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

def generate_prompt_for_rows(excel_path, row_numbers):
    # Read the Excel file
    df = pd.read_excel(excel_path)

    for row_num in row_numbers:
        try:
            # Adjust for zero-based indexing
            index = row_num - 1
            if index < 0 or index >= len(df):
                print(f"Row {row_num} is out of bounds.")
                continue

            row = df.iloc[index]

            if row.isnull().all():
                print(f"Row {row_num} is empty. Skipping.")
                continue

            cve_id = row['id']
            commit_sha = row['link'].split('/')[-1]
            folder_name_part = f"{cve_id}_{commit_sha}"
            parent_folder = "your path"
            folder_name = None

            # Locate the correct folder based on the folder naming convention
            for folder in os.listdir(parent_folder):
                if folder.endswith(folder_name_part):
                    folder_name = os.path.join(parent_folder, folder)
                    break

            if folder_name is None or not os.path.exists(folder_name):
                print(f"Folder not found for {folder_name_part}")
                continue

            info_json_path = os.path.join(folder_name, "info.json")

            if not os.path.exists(info_json_path):
                print(f"info.json not found for {folder_name}")
                continue

            with open(info_json_path, "r") as f:
                info_data = json.load(f)

            # Extract candidate list from Excel
            candidate_list_str = row.get('candidate', '')
            if pd.isnull(candidate_list_str):
                candidate_list = []
            else:
                candidate_list = [s.strip() for s in candidate_list_str.split(',')]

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

            # Get the CVSS vectorString
            cvss_vector_string = get_cvss_vector_string(cve_id)
            prompt_content = {
                "role": "You are a software analysis tool, responsible for processing a list of candidate functions and related patch information to filter out irrelevant changes.",
                "task": "Analyze the commit patch and apply filtering rules to exclude functions that have undergone non-significant changes from the candidate list. After filtering, return the updated candidate list **exactly in the same format as provided**, ensuring no extra characters, spaces, or line breaks are introduced. The function paths and parameters must remain unchanged.",
                "information": {
                    "Candidate List": candidate_list,
                    "Patch Information": files_info
                },
                "rules": {
                    "1": "Exclude functions if the only modification is changing the function access modifier (e.g., switching between private and public).",
                    "2": "Exclude functions if the only modification is altering the function scope (e.g., changing between inline and global).",
                    "3": "Exclude functions if the only modification is converting between static and non-static states.",
                    "4": "Exclude functions if the only modification is renaming the function, without altering its type signature or parameters.",
                    "5": "Exclude functions if the only modification is a non-functional change, such as adding log statements or print outputs.",
                    "6": "Exclude functions if the modification solely involves adding testing-related information.",
                    "7": "Exclude functions if the modification is a structural optimization without functional impact (e.g., logical simplifications like 'p != NULL' to '!p', operator changes like 'a = a + b' to 'a += b', or removing redundant conditions).",
                    "8": "If a function has been deleted, do not remove it from the candidate list.",
                    "9": "Return the updated candidate list in the **exact original format**, ensuring consistency in structure.",
                    "9.1": "Maintain full function paths, relevant identifiers, and parameter lists as they appear in the original input.",
                    "9.2": "Expected format:",
                    "Modified Functions:": [
                        "[Index]. [File Path]/[Class Name]/[Function Name]([Parameter List])",
                        "... (One or more modified functions in this format)"
                    ],
                    "Modified Called Functions:": [
                        "[Index]. [File Path]/[Function Name]",
                        "... (One or more modified called functions in this format)"
                    ],
                }
            }

            prompt_json_path = os.path.join(folder_name, "changecandidate.json")
            with open(prompt_json_path, "w") as f:
                json.dump(prompt_content, f, indent=4)

        except Exception as e:
            print(f"An error occurred while processing row {row_num}: {e}")
            continue

# Specify the path to your Excel file and the list of row numbers to process
excel_path = "your excel"
row_numbers = [1] # line to process

generate_prompt_for_rows(excel_path, row_numbers)
