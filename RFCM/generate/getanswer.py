import os
import json
import openai
import pandas as pd


openai.api_key = "your key here"

def read_prompt_from_json(file_path):
    with open(file_path, 'r', encoding='utf-8') as file:
        data = json.load(file)
    return data


def build_messages_from_prompt(data):
    system_content = ("Role:\n" + json.dumps(data['role'], indent=2) + "Task:\n" + json.dumps(data['task'], indent=2))
    user_content = (
        "Information:\n" + json.dumps(data['information'], indent=2) +
        "Rules:\n" + json.dumps(data['rules'], indent=2)
    )

    messages = [
        {"role": "system", "content": system_content},
        {"role": "user", "content": user_content}
    ]

    return messages


def call_gpt_4o(messages, temperature=0.0, seed=42):
    response = openai.ChatCompletion.create(
        model="gpt-4o",
        messages=messages,
        temperature=temperature,
        user="test_user",
    )

    return response['choices'][0]['message']['content']


def find_folder_path(base_path, folder_name):
    for root, dirs, files in os.walk(base_path):
        for dir_name in dirs:
            if dir_name.endswith(f"_{folder_name}"):
                return os.path.join(root, dir_name)
    return None


def main(row_numbers):
    excel_file_path = "your excel"
    df = pd.read_excel(excel_file_path)

    # 遍历指定行号
    for row_num in row_numbers:
        index = row_num - 1
        try:
            row = df.iloc[index]

            if pd.isnull(row['id']) or pd.isnull(row['link']):
                continue

            id_value = row['id']
            link_value = row['link']

            folder_name = f"{id_value}_{link_value.split('/')[-1]}"

            base_path = "root path store repo"
            folder_path = find_folder_path(base_path, folder_name)

            if folder_path:
                json_file_path = os.path.join(folder_path, "your_name.json")

                if os.path.exists(json_file_path):
                    data = read_prompt_from_json(json_file_path)

                    messages = build_messages_from_prompt(data)
                    print(f"Processing row {row_num}: {messages}")

                    response = call_gpt_4o(messages)
                    df.at[index, 'answer'] = response
                else:
                    print(f"prompt_para.json not found in: {folder_path}")
                    df.at[index, 'answer'] = "your_name.json not found"
            else:
                print(f"Folder not found for: {folder_name}")
                df.at[index, 'answer'] = "Folder not found"

        except Exception as e:
            print(f"Error processing row {row_num}: {e}")
            df.to_excel(excel_file_path, index=False)
            print("An error occurred. Processing stopped. Results saved to Excel.")
            return

    df.to_excel(excel_file_path, index=False)
    print("Processing complete. Results saved to Excel.")

if __name__ == "__main__":
    # line to process
    row_numbers = list(range(1, 1200))

    main(row_numbers)
