from tree_sitter import Language, Parser
import tree_sitter_go as ts_go
from .base_handlers import LanguageHandler
import os
import re

class GoHandler(LanguageHandler):
    def __init__(self):

        GO_LANGUAGE = Language(ts_go.language())
        parser = Parser()
        parser.language = GO_LANGUAGE
        super().__init__(parser=parser)

    def read_file(self, file_path):
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            return f.read()

    def extract_functions(self, source_code):
        tree = self.parser.parse(bytes(source_code, 'utf8'))
        root_node = tree.root_node

        functions = {}

        def walk(node, class_name=None, depth=0):
            if depth > 100:
                return

            if node.type == 'type_spec':

                type_name_node = node.child_by_field_name('name')
                if type_name_node:
                    current_class_name = type_name_node.text.decode('utf-8')
                else:
                    current_class_name = class_name


                for child in node.children:
                    walk(child, current_class_name, depth + 1)

            elif node.type == 'function_declaration' or node.type == 'method_declaration':

                func_name_node = node.child_by_field_name('name')
                parameters_node = node.child_by_field_name('parameters')

                if func_name_node:
                    func_name = func_name_node.text.decode('utf-8')
                    parameters = parameters_node.text.decode('utf-8') if parameters_node else "()"
                    if class_name:
                        func_signature = f"{class_name}/{func_name}{parameters}"
                    else:
                        func_signature = f"{func_name}{parameters}"

                    func_start = node.start_point[0]
                    func_end = node.end_point[0]
                    func_code_lines = source_code.splitlines()[func_start:func_end + 1]
                    func_code = "\n".join(func_code_lines).strip()

                    functions[func_signature] = {
                        "code": func_code,
                        "node": node
                    }


                for child in node.children:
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
            else:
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

            if node.type == 'call_expression':

                function_node = node.child_by_field_name('function')
                if function_node:
                    called_func_name = self.get_full_name(function_node)
                    called_functions.append(called_func_name)


            for child in node.children:
                walk(child, depth + 1)

        walk(func_node)
        return called_functions

    def get_full_name(self, node):

        if node is None:
            return ''

        if node.type == 'identifier':
            return node.text.decode('utf-8')
        elif node.type == 'selector_expression':
            object_node = node.child_by_field_name('operand')
            method_node = node.child_by_field_name('field')

            obj = self.get_full_name(object_node) if object_node else ''
            method = method_node.text.decode('utf-8') if method_node else ''

            if obj and method:
                return f"{obj}.{method}"
            elif method:
                return method
            else:
                return obj
        elif node.type == 'call_expression':
            function_node = node.child_by_field_name('function')
            return self.get_full_name(function_node)
        else:
            return node.text.decode('utf-8') if node.text else ''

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
                if filename.endswith(".go"):
                    file_path = os.path.join(dirpath, filename)
                    source_code = self.read_file(file_path)
                    tree = self.parser.parse(bytes(source_code, 'utf8'))
                    root_node = tree.root_node

                    def walk(node, current_class_name=None, depth=0):
                        if depth > 100:
                            return

                        if node.type == 'type_spec':

                            class_name_node = node.child_by_field_name('name')
                            if class_name_node:
                                new_class_name = class_name_node.text.decode('utf-8')
                            else:
                                new_class_name = current_class_name


                            for child in node.children:
                                walk(child, new_class_name, depth + 1)

                        elif node.type == 'function_declaration' or node.type == 'method_declaration':
                            func_name_node = node.child_by_field_name('name')
                            if func_name_node:
                                func_name = func_name_node.text.decode('utf-8')
                                if func_name == function_name:

                                    if class_name and current_class_name != class_name:
                                        return
                                    func_start = node.start_point[0]
                                    func_end = node.end_point[0]
                                    func_code_lines = source_code.splitlines()[func_start:func_end + 1]
                                    func_code = "\n".join(func_code_lines).strip()
                                    if current_class_name:
                                        full_signature = f"{current_class_name}/{func_name}"
                                    else:
                                        full_signature = func_name
                                    function_implementations.append(
                                        (file_path, full_signature, func_code)
                                    )
                        else:

                            for child in node.children:
                                walk(child, current_class_name, depth + 1)

                    walk(root_node)

        return function_implementations
