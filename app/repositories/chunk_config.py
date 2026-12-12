MAX_CHUNK_TOKENS = 220

TREE_SITTER_LANGUAGES = {
    "python",
    "javascript",
    "typescript",
    "tsx",
    "java",
    "go",
    "rust",
    "c",
    "cpp",
    "csharp",
    "ruby",
    "php",
    "kotlin",
    "swift",
}

HEADING_LANGUAGES = {"markdown", "restructuredtext"}

LANGUAGE_NODE_CONFIG = {
    "python": {
        "functions": {"function_definition"},
        "classes": {"class_definition"},
        "wrappers": {"decorated_definition"},
        "comments": {"comment"},
    },
    "javascript": {
        "functions": {"function_declaration", "method_definition", "arrow_function"},
        "classes": {"class_declaration"},
        "wrappers": {"export_statement"},
        "comments": {"comment"},
    },
    "typescript": {
        "functions": {"function_declaration", "method_definition"},
        "classes": {"class_declaration", "interface_declaration", "enum_declaration"},
        "wrappers": {"export_statement"},
        "comments": {"comment"},
    },
    "tsx": {
        "functions": {"function_declaration", "method_definition"},
        "classes": {"class_declaration", "interface_declaration", "enum_declaration"},
        "wrappers": {"export_statement"},
        "comments": {"comment"},
    },
    "java": {
        "functions": {"method_declaration", "constructor_declaration"},
        "classes": {"class_declaration", "interface_declaration", "enum_declaration"},
        "wrappers": set(),
        "comments": {"line_comment", "block_comment"},
    },
    "go": {
        "functions": {"function_declaration", "method_declaration"},
        "classes": {"type_declaration"},
        "wrappers": set(),
        "comments": {"comment"},
    },
    "rust": {
        "functions": {"function_item"},
        "classes": {"struct_item", "enum_item", "trait_item", "impl_item"},
        "wrappers": set(),
        "comments": {"line_comment", "block_comment"},
    },
    "c": {
        "functions": {"function_definition"},
        "classes": {"struct_specifier", "enum_specifier"},
        "wrappers": {"type_definition"},
        "comments": {"comment"},
    },
    "cpp": {
        "functions": {"function_definition"},
        "classes": {"class_specifier", "struct_specifier", "enum_specifier"},
        "wrappers": {"template_declaration"},
        "comments": {"comment"},
    },
    "csharp": {
        "functions": {"method_declaration", "constructor_declaration"},
        "classes": {"class_declaration", "struct_declaration", "interface_declaration", "enum_declaration"},
        "wrappers": {"namespace_declaration"},
        "comments": {"comment"},
    },
    "ruby": {
        "functions": {"method", "singleton_method"},
        "classes": {"class", "module"},
        "wrappers": set(),
        "comments": {"comment"},
    },
    "php": {
        "functions": {"function_definition", "method_declaration"},
        "classes": {"class_declaration", "interface_declaration", "trait_declaration"},
        "wrappers": set(),
        "comments": {"comment"},
    },
    "kotlin": {
        "functions": {"function_declaration"},
        "classes": {"class_declaration", "object_declaration", "interface_declaration"},
        "wrappers": set(),
        "comments": {"line_comment", "multiline_comment"},
    },
    "swift": {
        "functions": {"function_declaration"},
        "classes": {"class_declaration", "protocol_declaration"},
        "wrappers": set(),
        "comments": {"comment", "multiline_comment"},
    },
}


def estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4)


def format_embedding_text(
    path: str,
    language: str,
    name: str,
    content: str,
    parent: str | None = None,
) -> str:
    symbol = f"{parent}.{name}" if parent else name
    return f"{path} | {language} | {symbol}\n{content}"
