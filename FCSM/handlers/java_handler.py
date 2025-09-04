from tree_sitter import Language, Parser
import tree_sitter_java as ts_java
from .base_handlers import LanguageHandler
import os
import re

class JavaHandler(LanguageHandler):
    def __init__(self):

        JAVA_LANGUAGE = Language(ts_java.language())
        parser = Parser()
        parser.language = JAVA_LANGUAGE
        super().__init__(parser=parser)

    def read_file(self, file_path):
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            return f.read()

    def extract_functions(self, source_code):
        tree = self.parser.parse(source_code.encode('utf-8'))
        root_node = tree.root_node

        functions = {}

        def walk(node, class_name=None, depth=0):
            if depth > 100:
                return

            if node.type == 'class_declaration':

                class_name_node = node.child_by_field_name('name')
                if class_name_node:
                    current_class_name = class_name_node.text.decode('utf-8')
                else:
                    current_class_name = class_name


                body_node = node.child_by_field_name('body')
                if body_node:
                    for child in body_node.children:
                        walk(child, current_class_name, depth + 1)

            elif node.type == 'method_declaration' or node.type == 'constructor_declaration':

                method_name_node = node.child_by_field_name('name')
                parameters_node = node.child_by_field_name('parameters')

                if method_name_node:
                    method_name = method_name_node.text.decode('utf-8')
                else:
                    method_name = class_name if class_name else 'constructor'

                parameters = parameters_node.text.decode('utf-8') if parameters_node else "()"
                if class_name:
                    func_signature = f"{class_name}/{method_name}{parameters}"
                else:
                    func_signature = f"{method_name}{parameters}"

                func_start = node.start_point[0]
                func_end = node.end_point[0]
                func_code_lines = source_code.splitlines()[func_start:func_end + 1]
                func_code = "\n".join(func_code_lines).strip()

                functions[func_signature] = {
                    "code": func_code,
                    "node": node
                }


                body_node = node.child_by_field_name('body')
                if body_node:
                    for child in body_node.children:
                        walk(child, class_name, depth + 1)

            else:

                for child in node.children:
                    walk(child, class_name, depth + 1)

        walk(root_node)
        return functions

    def remove_comments_whitespace(self, code):
        code = re.sub(r'//.*?$', '', code, flags=re.MULTILINE)
        code = re.sub(r'/\*.*?\*/', '', code, flags=re.DOTALL)
        code = re.sub(r'\s+', '', code)
        return code

    def compare_functions(self, funcs_before, funcs_after):
        modified_funcs = []

        for func_signature, func_data in funcs_before.items():
            if func_signature not in funcs_after:
                modified_funcs.append(func_signature)
                continue

            code_before = self.remove_comments_whitespace(func_data["code"])
            code_after = self.remove_comments_whitespace(funcs_after[func_signature]["code"])

            if code_before != code_after:
                modified_funcs.append(func_signature)

        return modified_funcs

    def find_called_functions(self, func_node):
        called_functions = []

        def walk(node, depth=0):
            if depth > 100:
                return

            if node.type == 'method_invocation':

                method_name_node = node.child_by_field_name('name')
                if method_name_node:
                    called_func_name = method_name_node.text.decode('utf-8')
                    called_functions.append(called_func_name)


            for child in node.children:
                walk(child, depth + 1)

        walk(func_node)
        return called_functions

    def find_function_implementation(self, repo_path, function_signature):

        function_implementations = []

        if '/' in function_signature:
            class_name, func_part = function_signature.split('/', 1)
        else:
            class_name = None
            func_part = function_signature

        function_name = func_part.split('(')[0]

        for dirpath, _, filenames in os.walk(repo_path):
            for filename in filenames:
                if filename.endswith(".java"):
                    file_path = os.path.join(dirpath, filename)
                    source_code = self.read_file(file_path)
                    tree = self.parser.parse(source_code.encode('utf-8'))
                    root_node = tree.root_node

                    def walk(node, current_class_name=None, depth=0):
                        if depth > 100:
                            return

                        if node.type == 'class_declaration':

                            class_name_node = node.child_by_field_name('name')
                            if class_name_node:
                                new_class_name = class_name_node.text.decode('utf-8')
                            else:
                                new_class_name = current_class_name


                            body_node = node.child_by_field_name('body')
                            if body_node:
                                for child in body_node.children:
                                    walk(child, new_class_name, depth + 1)

                        elif node.type == 'method_declaration' or node.type == 'constructor_declaration':
                            method_name_node = node.child_by_field_name('name')
                            if method_name_node:
                                method_name = method_name_node.text.decode('utf-8')
                            else:

                                method_name = current_class_name if current_class_name else 'constructor'

                            if method_name == function_name:

                                if class_name and current_class_name != class_name:
                                    return
                                func_start = node.start_point[0]
                                func_end = node.end_point[0]
                                func_code_lines = source_code.splitlines()[func_start:func_end + 1]
                                func_code = "\n".join(func_code_lines).strip()
                                if current_class_name:
                                    full_signature = f"{current_class_name}/{method_name}"
                                else:
                                    full_signature = method_name
                                function_implementations.append(
                                    (file_path, full_signature, func_code)
                                )

                            body_node = node.child_by_field_name('body')
                            if body_node:
                                for child in body_node.children:
                                    walk(child, current_class_name, depth + 1)

                        else:

                            for child in node.children:
                                walk(child, current_class_name, depth + 1)

                    walk(root_node)

        return function_implementations
