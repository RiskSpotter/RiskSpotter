import os
import re
import requests
import json
import base64
from bs4 import BeautifulSoup
from openpyxl import load_workbook
import shutil
import time


GITHUB_TOKENS = ["your token"]
current_token_index = 0

def get_headers():
    global current_token_index
    token = GITHUB_TOKENS[current_token_index]
    current_token_index = (current_token_index + 1) % len(GITHUB_TOKENS)
    return {
        "Authorization": f"token {token}"
    }

def make_request(url, retries=3, delay=5):
    headers = get_headers()
    for i in range(retries):
        try:
            response = requests.get(url, headers=headers)
            if response.status_code == 404:
                print(f"Request failed with 404 Not Found for URL: {url}. Ignoring.")
                return None
            response.raise_for_status()
            return response
        except requests.exceptions.RequestException as e:
            print(f"Request failed: {e}. Retrying in {delay} seconds...")
            time.sleep(delay)
    print(f"Failed to make request after {retries} retries: {url}")
    return None

def get_nvd_info(cve_id):
    url = f'https://nvd.nist.gov/vuln/detail/{cve_id}'
    response = make_request(url)
    if response and response.status_code == 200:
        try:
            description_pattern = re.compile(r'<p data-testid="vuln-description">(.*?)</p>', re.DOTALL)
            cwe_pattern = re.compile(
                r'<tr data-testid="vuln-CWEs-row-\d+">\s*<td data-testid="vuln-CWEs-link-\d+">\s*<a href="http://cwe.mitre.org/data/definitions/\d+.html" target="_blank" rel="noopener noreferrer">(CWE-\d+)</a>\s*</td>\s*<td\s*data-testid="vuln-CWEs-link-\d+">(.*?)</td>',
                re.DOTALL)

            description = description_pattern.search(response.text)
            description = description.group(1).strip() if description else None

            cwe_matches = cwe_pattern.findall(response.text)
            cwe_ids = {}
            for cwe_id, cwe_name in cwe_matches:
                cwe_ids[cwe_id] = cwe_name.strip()
            if not cwe_ids:
                cwe_ids["no"] = "NVD-CWE-noinfo"

            return description, cwe_ids
        except Exception as e:
            print(f"Error parsing NVD page for {cve_id}: {e}")
            return None, {}
    return None, {}

def get_parent_commit_info_from_github(commit_link):
    response = make_request(commit_link)
    if response and response.status_code == 200:
        soup = BeautifulSoup(response.text, 'html.parser')
        parent_links = soup.find_all('a', class_='sha')
        if parent_links:
            parent_commit_url = parent_links[0]['href']
            parent_commit_full_id = parent_commit_url.split('/')[-1]
            has_multiple_parents = len(parent_links) > 1
            if has_multiple_parents:
                print(f"Multiple parents found: {[link.text for link in parent_links]}")
            else:
                print(f"Single parent found: {parent_commit_full_id}")
            return parent_commit_full_id, has_multiple_parents
    return None, False  

def download_file(repo_owner, repo_name, file_path, file_sha, dest_path, commit_sha):
    url = f'https://api.github.com/repos/{repo_owner}/{repo_name}/contents/{file_path}?ref={commit_sha}'
    response = make_request(url)
    if response and response.status_code == 200:
        file_content = base64.b64decode(response.json().get('content', ''))
        os.makedirs(os.path.dirname(dest_path), exist_ok=True)
        with open(dest_path, 'wb') as f:
            f.write(file_content)
        print(f"Downloaded file to {dest_path}")
    else:
        print(f"Failed to download file {file_path} from {url}")

def get_commit_info(repo_owner, repo_name, commit_sha):
    url = f'https://api.github.com/repos/{repo_owner}/{repo_name}/commits/{commit_sha}'
    response = make_request(url)
    if response and response.status_code == 200:
        data = response.json()
        commit_message = data['commit']['message']
        files = data.get('files', [])
        repo_info = {
            'repo_owner': repo_owner,
            'repo_name': repo_name,
            'commit_sha': commit_sha,
            'url': f'git@github.com:{repo_owner}/{repo_name}.git'
        }
        return commit_message, files, repo_info
    return None, None, None

def extract_references(commit_message):
    cve_pattern = re.compile(r'\b(CVE-\d{4}-\d+)\b', re.IGNORECASE)
    issue_pr_pattern = re.compile(r'#(\d+)', re.IGNORECASE)
    cve_references = cve_pattern.findall(commit_message)
    issue_pr_references = issue_pr_pattern.findall(commit_message)
    return cve_references, issue_pr_references

def fetch_issue_or_pr(repo_owner, repo_name, number):
    url = f'https://api.github.com/repos/{repo_owner}/{repo_name}/issues/{number}'
    response = make_request(url)
    if response and response.status_code == 200:
        return response.json()
    return None

def process_cve(index, cve_id, commit_link):
    commit_sha = commit_message = None
    files = []
    repo_info = None
    description = None
    cwe_ids = {}
    current_repo_path = previous_repo_path = None
    has_multiple_parents = False
    references_info = {}
    previous_commit_sha = None

    try:
        description, cwe_ids = get_nvd_info(cve_id)
        if not description or not cwe_ids:
            raise Exception(f'Failed to retrieve NVD information for {cve_id}')


        previous_commit_sha, has_multiple_parents = get_parent_commit_info_from_github(commit_link)

        parts = commit_link.split('/')
        repo_owner = parts[3]
        repo_name = parts[4]
        commit_sha = parts[-1]


        commit_message, files, repo_info = get_commit_info(repo_owner, repo_name, commit_sha)
        if not commit_message or not repo_info:
            commit_message = ''


        cve_references, issue_pr_references = extract_references(commit_message)

        for ref in issue_pr_references:
            issue_info = fetch_issue_or_pr(repo_owner, repo_name, ref)
            if issue_info:
                references_info[f"#{ref}"] = issue_info

        references_info['CVE'] = cve_references


        output_path = os.path.join(output_dir, f'{index:04d}_{cve_id}_{commit_sha}')
        if os.path.exists(output_path):
            shutil.rmtree(output_path)
        os.makedirs(output_path, exist_ok=True)

        current_repo_path = os.path.join(output_path, 'current_repo')
        previous_repo_path = os.path.join(output_path, 'previous_repo')
        for file in files:
            file_path = file['filename']
            file_sha = file['sha']
            file_status = file['status']
            dest_file_path = os.path.join(current_repo_path, file_path)
            if file_status != 'removed':
                download_file(repo_owner, repo_name, file_path, file_sha, dest_file_path, commit_sha)

            if file_status in ['modified', 'removed']:
                parent_dest_file_path = os.path.join(previous_repo_path, file_path)
                download_file(repo_owner, repo_name, file_path, file_sha, parent_dest_file_path, previous_commit_sha)

        info = {
            "CVE_ID": cve_id,
            "Description": description,
            "CWE_IDs": cwe_ids,
            "Commit_Message": commit_message,
            "Files": files,
            "Repo_Info": repo_info,
            "Has_Multiple_Parents": has_multiple_parents,
            "Current_Repo_Path": current_repo_path,
            "Previous_Repo_Path": previous_repo_path,
            "Previous_Commit_SHA": previous_commit_sha,
            "References": references_info
        }

        with open(os.path.join(output_path, 'info.json'), 'w') as f:
            json.dump(info, f, indent=4)


        print(f"{index}_{cve_id}_{commit_link} success")
        write_log(success_log, f"{index}_{cve_id}_{commit_link} success")

    except Exception as e:
        error_message = f"{index}_{cve_id}_{commit_link} failed: {str(e)}"

        write_log(failure_log, error_message)
        print(error_message)


input_excel = "commit link path"
wb = load_workbook(input_excel)
ws = wb.active


header = {cell.value: idx for idx, cell in enumerate(ws[1], start=0)}
id_col = header.get("id", None)
link_col = header.get("link", None)


if id_col is None or link_col is None:
    raise ValueError("Excel lack 'id' or 'link' column ")


output_dir = "output path"
os.makedirs(output_dir, exist_ok=True)


success_log = os.path.join(output_dir, 'success_log.txt')
failure_log = os.path.join(output_dir, 'failure_log.txt')
progress_file = os.path.join(output_dir, 'progress.txt')

def write_log(log_file, message):
    with open(log_file, 'a') as f:
        f.write(message + '\n')

def save_progress(progress):
    with open(progress_file, 'w') as f:
        f.write(str(progress))

def load_progress():
    if os.path.exists(progress_file):
        with open(progress_file, 'r') as f:
            return int(f.read().strip())
    return 0


rows_to_process = list(range(1, 382))

for row_num in rows_to_process:
    row = ws[row_num + 1]
    cve_id = row[id_col].value
    commit_link = row[link_col].value
    process_cve(row_num, cve_id, commit_link)
