import os
import json
import pandas as pd
import re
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
    df = pd.read_excel(excel_path)

    for row_num in row_numbers:
        try:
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

            candidate_list_str = row.get('candidate', '')
            if pd.isnull(candidate_list_str):
                candidate_list = []
            else:
                candidate_list = candidate_list_str

            preoutput = row.get('preanswer', '')
            if pd.isnull(preoutput):
                preanswer = []
            else:
                preanswer = preoutput

            files_info = []
            for file in info_data["Files"]:
                file_path = file["filename"]
                file_name = os.path.basename(file_path)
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
                "role": "You are a security expert with the knowledge of NVD (National Vulnerability Database) and CVE (Common Vulnerabilities and Exposures), proficient in program analysis and vulnerabilities detection.",
                "task": "You must first consider all the functions in the candidate list to be risky functions. You can consider all of them as risky functions first, and then remove non-functional modifications, such as print information modification and such as changing private to public. I will also give you the output from a previous model — please double-check its correctness.",
                "information": {
                    "Candidate List": candidate_list,
                    "Commit": {
                        "files": files_info
                    },
                    "Pre Output": preanswer
                },
                "rules": {
                    "1": "If the Candidate List is not empty, the generated risky function must be chosen from it. Please note that the functions in the Candidate List are basically risky functions, except for formatting optimization and printing information",
                    "2": "With regard to the consideration of software supply chain security, the concept of a risky function refers to functions associated with vulnerabilities that could be exploited by attackers, or they may contribute to system instability if not handled correctly.",
                    "3": "Please output the risky function, and provide a detailed explanation for each identified function. Just output these two things! Output format:'Risky function:\n 1.[file_name]/[function_name]\n 2.[file_name]/[function_name]\n...\n Explanation:...'"
                }
            }


            prompt_json_path = os.path.join(folder_name, "prompt_new.json")
            with open(prompt_json_path, "w") as f:
                json.dump(prompt_content, f, indent=4)

        except Exception as e:
            print(f"An error occurred while processing row {row_num}: {e}")
            continue

# Specify the path to your Excel file and the list of row numbers to process
excel_path = "your excel"
row_numbers = list(range(1, 200))

generate_prompt_for_rows(excel_path, row_numbers)
