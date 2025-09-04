import os
import re
import requests
import json
from bs4 import BeautifulSoup
from github import Github
from git import Repo, GitCommandError
from openpyxl import load_workbook
import time


GITHUB_TOKENS = [
    #your tokens here
]
current_token_index = 0

def get_headers():
    global current_token_index
    token = GITHUB_TOKENS[current_token_index]
    current_token_index = (current_token_index + 1) % len(GITHUB_TOKENS)
    return {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json"
    }

def make_request(url):
    headers = get_headers()
    response = requests.get(url, headers=headers)
    return response

def get_nvd_info(cve_id):
    url = f'https://nvd.nist.gov/vuln/detail/{cve_id}'
    response = requests.get(url)
    if response.status_code == 200:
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
    response = requests.get(commit_link)
    if response.status_code == 200:
        soup = BeautifulSoup(response.text, 'html.parser')
        parent_link = soup.find('a', class_='sha')
        if parent_link:
            parent_commit_url = parent_link['href']
            parent_commit_full_id = parent_commit_url.split('/')[-1]
            has_multiple_parents = len(soup.find_all('a', class_='sha')) > 1
            print(f"Full Parent commit found: {parent_commit_full_id}")
            return parent_commit_full_id, has_multiple_parents
    raise Exception(f"Failed to retrieve parent commit from {commit_link}")

def clone_repo(repo_url, commit_sha, dest_dir):
    try:
        # clone repo
        repo = Repo.clone_from(repo_url, dest_dir)
        return repo
    except GitCommandError as e:
        print(f"Git clone failed for repo {repo_url} with commit {commit_sha}: {e}")
        raise

def get_commit_info(repo_owner, repo_name, commit_sha):
    url = f'https://api.github.com/repos/{repo_owner}/{repo_name}/commits/{commit_sha}'
    response = make_request(url)
    if response.status_code == 200:
        data = response.json()
        commit_message = data['commit']['message']
        files = data['files'] if 'files' in data else []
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
    # get issue
    url = f'https://api.github.com/repos/{repo_owner}/{repo_name}/issues/{number}'
    response = make_request(url)
    if response.status_code == 200:
        return response.json()

    # get pull request
    url = f'https://api.github.com/repos/{repo_owner}/{repo_name}/pulls/{number}'
    response = make_request(url)
    if response.status_code == 200:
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
        # get nvd
        description, cwe_ids = get_nvd_info(cve_id)
        if not description or not cwe_ids:
            raise Exception(f'Failed to retrieve NVD information for {cve_id}')

        # parent commit
        previous_commit_sha, has_multiple_parents = get_parent_commit_info_from_github(commit_link)

        parts = commit_link.split('/')
        repo_owner = parts[3]
        repo_name = parts[4]
        commit_sha = parts[-1]
        repo_url = f'git@github.com:{repo_owner}/{repo_name}.git'  

        # mk os
        output_path = os.path.join(output_dir, f'{index:04d}_{cve_id}_{commit_sha}')
        os.makedirs(output_path, exist_ok=True)

        # clone current repo
        current_repo_path = os.path.join(output_path, 'current_repo')
        try:
            current_repo = clone_repo(repo_url, commit_sha, current_repo_path)
        except GitCommandError as e:
            write_log(failure_log, f"{index}_{cve_id}_{commit_link} failed: {str(e)}")
            return

        # get commit
        commit_message, files, repo_info = get_commit_info(repo_owner, repo_name, commit_sha)
        if not commit_message or not repo_info:
            raise Exception(f'Failed to retrieve commit information from GitHub API for {commit_link}')

        # check reference
        cve_references, issue_pr_references = extract_references(commit_message)

        for ref in issue_pr_references:
            issue_info = fetch_issue_or_pr(repo_owner, repo_name, ref)
            if issue_info:
                references_info[f"#{ref}"] = issue_info

        references_info['CVE'] = cve_references

        # clone previous repo
        previous_repo_path = os.path.join(output_path, 'previous_repo')
        try:
            previous_repo = clone_repo(repo_url, previous_commit_sha, previous_repo_path)
        except GitCommandError as e:
            write_log(failure_log, f"Failed to clone previous commit {previous_commit_sha} for {cve_id}: {str(e)}")
            previous_repo_path = None

        # store json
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

        # success
        print(f"{index}_{cve_id}_{commit_link} success")
        write_log(success_log, f"{index}_{cve_id}_{commit_link} success")

    except Exception as e:
        error_message = f"{index}_{cve_id}_{commit_link} failed: {str(e)}"
        # failure
        write_log(failure_log, error_message)
        print(error_message)


input_excel = 'xxx.xlsx'  # give excel
wb = load_workbook(input_excel)
ws = wb.active

# id is cve,link is commit link
header = {cell.value: idx for idx, cell in enumerate(ws[1], start=0)}
id_col = header.get("id", None)
link_col = header.get("link", None)

# check column
if id_col is None or link_col is None:
    raise ValueError("no 'id' or 'link' column")

# output
output_dir = 'output'
os.makedirs(output_dir, exist_ok=True)

# log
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

# process line
rows_to_process = [1,2,3,4,5]

for row_num in rows_to_process:
    row = ws[row_num + 1]
    cve_id = row[id_col].value
    commit_link = row[link_col].value
    process_cve(row_num, cve_id, commit_link)

