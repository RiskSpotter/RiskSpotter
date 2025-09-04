import os
import re
import requests
import json
import shutil
import time
import zipfile
from bs4 import BeautifulSoup
from openpyxl import load_workbook

#if you can't download with git, you can use this!

GITHUB_TOKENS = ["your token here"]

current_token_index = 0

def get_headers():
    global current_token_index
    token = GITHUB_TOKENS[current_token_index]
    current_token_index = (current_token_index + 1) % len(GITHUB_TOKENS)
    return {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github.v3+json"
    }

def sanitize_filename(filename):
    replacements = {
        '<': '(', '>': ')', ':': '-', '"': "'",
        '/': '-', '\\': '-', '|': '!', '?': '', '*': '',
    }
    sanitized_name = re.sub(r'[<>:"/\\|?*]', lambda x: replacements.get(x.group(), '_'), filename)
    sanitized_name = re.sub(r'^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(\..*)?$', '_reserved', sanitized_name, flags=re.IGNORECASE)
    return sanitized_name


def make_request(url, retries=3, delay=5):
    headers = get_headers()
    for i in range(retries):
        try:
            response = requests.get(url, headers=headers)
            response.raise_for_status()
            return response
        except requests.exceptions.RequestException as e:
            print(f"Request failed: {e}. Retrying in {delay} seconds... ({i+1}/{retries})")
            time.sleep(delay)
    print(f"Failed to make request after {retries} retries: {url}")
    return None  # Return None instead of raising an exception


def get_nvd_info(cve_id):
    url = f'https://nvd.nist.gov/vuln/detail/{cve_id}'
    response = make_request(url)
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
    response = make_request(commit_link)
    if response.status_code == 200:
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
    raise Exception(f"Failed to retrieve parent commit from {commit_link}")


def download_and_extract_repo(repo_owner, repo_name, commit_sha, dest_path):
    if os.path.exists(dest_path):
        shutil.rmtree(dest_path)
        print(f"Removed existing directory: {dest_path}")

    url = f'https://github.com/{repo_owner}/{repo_name}/archive/{commit_sha}.zip'
    response = make_request(url)
    if response.status_code == 200:
        zip_path = os.path.join(dest_path, f'{commit_sha}.zip')
        os.makedirs(dest_path, exist_ok=True)
        with open(zip_path, 'wb') as f:
            f.write(response.content)
        print(f"Downloaded repository to {zip_path}")

        try:
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                for member in zip_ref.namelist():
                    member_dir, member_name = os.path.split(member)
                    sanitized_member_name = sanitize_filename(member_name)

                    sanitized_member = os.path.join(member_dir, sanitized_member_name)
                    member_path = os.path.join(dest_path, sanitized_member)

                    if member.endswith('/'):
                        os.makedirs(member_path, exist_ok=True)
                    else:
                        os.makedirs(os.path.dirname(member_path), exist_ok=True)
                        with open(member_path, 'wb') as out_file:
                            out_file.write(zip_ref.read(member))

            os.remove(zip_path)
            return True
        except Exception as e:
            print(f"Error extracting or renaming repository: {e}")
            return False
    return False

def get_commit_info(repo_owner, repo_name, commit_sha):
    url = f'https://api.github.com/repos/{repo_owner}/{repo_name}/commits/{commit_sha}'
    response = make_request(url)
    if response.status_code == 200:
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
    if response:
        if response.status_code == 200:
            return response.json()
        elif response.status_code == 404:
            print(f"Issue or PR #{number} not found in {repo_owner}/{repo_name}. Returning empty string.")
            return ''
    print(f"Failed to fetch issue or PR #{number} from {repo_owner}/{repo_name}")
    return ''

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

        success = download_and_extract_repo(repo_owner, repo_name, commit_sha, current_repo_path)

        if previous_commit_sha:
            download_and_extract_repo(repo_owner, repo_name, previous_commit_sha, previous_repo_path)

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

        return success

    except Exception as e:
        print(f"{index}_{cve_id}_{commit_link} failed: {str(e)}")
        return False

input_excel = 'your excel'
wb = load_workbook(input_excel)
ws = wb.active

header = {cell.value: idx for idx, cell in enumerate(ws[1], start=0)}
id_col = header.get("id", None)
link_col = header.get("link", None)

output_dir = 'root path'
os.makedirs(output_dir, exist_ok=True)

download_log = os.path.join(output_dir, 'downloadzip.txt')

rows_to_process = [1] #process line number

with open(download_log, 'w') as log_file:
    for row_num in rows_to_process:
        row = ws[row_num + 1]
        cve_id = row[id_col].value
        commit_link = row[link_col].value

        success = process_cve(row_num, cve_id, commit_link)
        if success:
            log_file.write(f"{row_num:04d}success\n")
            print(f"{row_num:04d}success")
        else:
            log_file.write(f"{row_num:04d}fail\n")
            print(f"{row_num:04d}fail")
