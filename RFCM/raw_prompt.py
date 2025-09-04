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
    nvd_json_path = f"E:\\commit\\0000_nvd_feed\\nvdcve-1.1-{year}.json\\nvdcve-1.1-{year}.json"

    if not os.path.exists(nvd_json_path):
        print(f"NVD JSON file not found for year {year}")
        return None

    with open(nvd_json_path, "r", encoding="utf-8") as f:  
        nvd_data = json.load(f)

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

def generate_prompt_for_range(excel_path, start_row, end_row):
    # Read the Excel file
    df = pd.read_excel(excel_path)

    # Iterate through the specified row range
    for index, row in df.iloc[start_row - 1:end_row].iterrows():
        cve_id = row['id']
        commit_sha = row['link'].split('/')[-1]
        folder_name_part = f"{cve_id}_{commit_sha}"
        parent_folder = "your path here"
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

        files_info = []
        for file in info_data["Files"]:
            if not is_irrelevant_file(file["filename"]) and not is_irrelevant_path(file["filename"]) and "patch" in file:
                files_info.append({"filename": file["filename"], "patch": file["patch"]})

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
            "task": "Identify and explain risky functions in the 'before' code snippets of the provided commit patch, following the given rules. To complete this task, analyze the commit patch and consider the following information such as CVE details, commit information, and other relevant references.",
            "information": {
                "CVE": {
                    "CVE_ID": info_data["CVE_ID"],
                    "CVE_Description": info_data["Description"],
                    "CVE_CVSS": cvss_vector_string,  # Add the CVSS vectorString here
                    "CWE_IDs": info_data["CWE_IDs"]
                },
                "Commit": {
                    "message": info_data["Commit_Message"],
                    "files": files_info
                },
                "References": references_info
            },
            "rules": {
                "1": "With regard to the consideration of software supply chain security, the concept of a risky function refers to functions associated with vulnerabilities that could be exploited by attackers, or they may contribute to system instability if not handled correctly.",
                "2": "When identifying risky functions, please consider both upstream risky functions and downstream risk functions. An upstream risky function is defined as a function that (1) appears in the 'before' code snippets of the patch, (2) is calls other risky functions in the project, and (3) is not part of a third-party library. A downstream risky function is defined as a function that (1) appears in the 'before' code snippets of the patch, (2) is called by other risky functions (3) is not part of a third-party library. ",
                "3": "Strictly exclude any function that does not contain lines with '+' or '-' tags from being marked as a risky function. Functions not directly modified should not be considered risky.",
                "4": "A vulnerable function mentioned in the CVE description may not be equal to a risky function. A vulnerable function can be a risky function if it is modified in the patch. ",
                "5": "Strictly exclude all functions used for testing because test functions are not part of the production code and should not be considered risky.",
                "6": "Please output the risk function, and provide a detailed explanation for each identified function. Just output these two things! Output format:'Risky function:\n 1.[file_name]/[function_name]\n 2.[file_name]/[function_name]\n...\n Explanation:...'"
            }
        }

        prompt_json_path = os.path.join(folder_name, "prompt.json")
        with open(prompt_json_path, "w") as f:
            json.dump(prompt_content, f, indent=4)
        #print(json.dumps(prompt_content, indent=4))
        #print(f"Generated prompt.json for {folder_name}")

# Specify the path to your Excel file and the range of rows to process
excel_path = "your input path"

# Set the line to process
start_row = 1
end_row = 2000

generate_prompt_for_range(excel_path, start_row, end_row)
