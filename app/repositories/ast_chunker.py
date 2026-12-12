from tree_sitter import Parser
from tree_sitter_language_pack import get_language

from app.repositories.chunk_config import (
    LANGUAGE_NODE_CONFIG,
    MAX_CHUNK_TOKENS,
    estimate_tokens,
    format_embedding_text,
)
from app.repositories.models import CodeChunk


NAME_NODE_TYPES = {
    "identifier",
    "type_identifier",
    "property_identifier",
    "simple_identifier",
    "name",
    "constant",
}


class TreeSitterChunker:

    def __init__(self, max_tokens: int = MAX_CHUNK_TOKENS):
        self.max_tokens = max_tokens

    def _extract_name(self, node, source_bytes: bytes) -> str | None:
        name_node = node.child_by_field_name("name")
        if name_node is not None:
            return source_bytes[name_node.start_byte:name_node.end_byte].decode(
                "utf-8", errors="replace"
            )
        for child in node.children:
            if child.type in NAME_NODE_TYPES:
                return source_bytes[child.start_byte:child.end_byte].decode(
                    "utf-8", errors="replace"
                )
            if child.type in {"type_spec", "variable_declarator", "function_declarator"}:
                nested = self._extract_name(child, source_bytes)
                if nested:
                    return nested
        return None

    def _structure_type(self, node_type: str, is_method: bool = False) -> str:
        if is_method:
            return "method"
        if "interface" in node_type or "protocol" in node_type:
            return "interface"
        if "struct" in node_type:
            return "struct"
        if "enum" in node_type:
            return "enum"
        if "impl" in node_type:
            return "impl"
        if "trait" in node_type:
            return "trait"
        if "class" in node_type or "module" in node_type or "object" in node_type or node_type == "type_declaration":
            return "class"
        return "function"

    def _split_lines_to_budget(
        self,
        code_file,
        lines: list[str],
        start_line: int,
        structure_type: str,
        name: str,
        parent: str | None,
    ) -> list[CodeChunk]:
        chunks = []
        buf: list[str] = []
        buf_start = start_line

        for offset, line in enumerate(lines):
            candidate = "\n".join(buf + [line]) if buf else line
            if buf and estimate_tokens(candidate) > self.max_tokens:
                content = "\n".join(buf)
                chunks.append(
                    self._make_chunk(
                        code_file,
                        content,
                        structure_type,
                        name,
                        parent,
                        buf_start,
                        buf_start + len(buf) - 1,
                    )
                )
                buf = [line]
                buf_start = start_line + offset
            else:
                buf.append(line)

        if buf:
            content = "\n".join(buf)
            chunks.append(
                self._make_chunk(
                    code_file,
                    content,
                    structure_type,
                    name,
                    parent,
                    buf_start,
                    buf_start + len(buf) - 1,
                )
            )
        return chunks

    def _make_chunk(
        self,
        code_file,
        content: str,
        structure_type: str,
        name: str,
        parent: str | None,
        start_line: int,
        end_line: int,
    ) -> CodeChunk:
        return CodeChunk(
            content=content,
            embedding_text=format_embedding_text(
                str(code_file.path),
                code_file.language,
                name,
                content,
                parent=parent,
            ),
            path=code_file.path,
            language=code_file.language,
            structure_type=structure_type,
            name=name,
            parent=parent,
            start_line=start_line,
            end_line=end_line,
        )

    def _unwrap_node(self, node, cfg: dict):
        if node.type in cfg["wrappers"]:
            for child in node.children:
                if child.type in cfg["functions"] or child.type in cfg["classes"]:
                    return child
        return node

    def _collect_methods(self, class_node, cfg: dict) -> list:
        methods = []
        stack = list(class_node.children)
        while stack:
            n = stack.pop(0)
            unwrapped = self._unwrap_node(n, cfg)
            if unwrapped.type in cfg["functions"]:
                methods.append(unwrapped)
            elif n.type in {"block", "class_body", "declaration_list", "field_declaration_list", "interface_body"}:
                stack = list(n.children) + stack
        return methods

    def create_chunks(self, code_file) -> list[CodeChunk] | None:
        cfg = LANGUAGE_NODE_CONFIG.get(code_file.language)
        if cfg is None or not code_file.content.strip():
            return [] if not code_file.content.strip() else None

        try:
            parser = Parser(get_language(code_file.language))
            source_bytes = code_file.content.encode("utf-8")
            tree = parser.parse(source_bytes)
        except Exception:
            return None

        if tree.root_node.has_error:
            return None

        lines = code_file.content.splitlines()
        total_lines = len(lines)
        raw_segments: list[tuple[int, int, str, str, str | None]] = []
        pending_comment_start: int | None = None
        cursor_line = 1

        root_children = list(tree.root_node.children)
        if len(root_children) == 1 and root_children[0].type in {"program", "module", "translation_unit", "compilation_unit"}:
            root_children = list(root_children[0].children)

        for node in root_children:
            s_line = node.start_point[0] + 1
            e_line = node.end_point[0] + 1

            if node.type in cfg["comments"]:
                if pending_comment_start is None:
                    pending_comment_start = s_line
                continue

            target = self._unwrap_node(node, cfg)
            is_fn = target.type in cfg["functions"]
            is_cls = target.type in cfg["classes"]

            if not (is_fn or is_cls):
                pending_comment_start = None
                continue

            eff_start = pending_comment_start or s_line
            pending_comment_start = None

            if eff_start > cursor_line:
                gap_text = "\n".join(lines[cursor_line - 1:eff_start - 1])
                if gap_text.strip():
                    raw_segments.append(
                        (cursor_line, eff_start - 1, "module", code_file.path.name, None)
                    )

            sym_name = self._extract_name(target, source_bytes) or code_file.path.name
            stype = self._structure_type(target.type)
            node_text = "\n".join(lines[eff_start - 1:e_line])

            if is_cls and estimate_tokens(node_text) > self.max_tokens:
                methods = self._collect_methods(target, cfg)
                if methods:
                    first_m_line = methods[0].start_point[0] + 1
                    if first_m_line > eff_start:
                        raw_segments.append((eff_start, first_m_line - 1, stype, sym_name, None))
                    m_cursor = first_m_line
                    for m in methods:
                        ms = m.start_point[0] + 1
                        me = m.end_point[0] + 1
                        if ms > m_cursor:
                            gap = "\n".join(lines[m_cursor - 1:ms - 1])
                            if gap.strip():
                                raw_segments.append((m_cursor, ms - 1, stype, sym_name, None))
                        mname = self._extract_name(m, source_bytes) or "method"
                        raw_segments.append((ms, me, "method", mname, sym_name))
                        m_cursor = me + 1
                    if m_cursor <= e_line:
                        tail = "\n".join(lines[m_cursor - 1:e_line])
                        if tail.strip():
                            raw_segments.append((m_cursor, e_line, stype, sym_name, None))
                else:
                    raw_segments.append((eff_start, e_line, stype, sym_name, None))
            else:
                raw_segments.append((eff_start, e_line, stype, sym_name, None))

            cursor_line = e_line + 1

        if cursor_line <= total_lines:
            tail = "\n".join(lines[cursor_line - 1:total_lines])
            if tail.strip():
                raw_segments.append((cursor_line, total_lines, "module", code_file.path.name, None))

        if not raw_segments:
            return self._split_lines_to_budget(
                code_file, lines, 1, "module", code_file.path.name, None
            )

        chunks: list[CodeChunk] = []
        for s_line, e_line, stype, name, parent in raw_segments:
            seg_lines = lines[s_line - 1:e_line]
            seg_text = "\n".join(seg_lines)
            if not seg_text.strip():
                continue
            if estimate_tokens(seg_text) <= self.max_tokens:
                chunks.append(
                    self._make_chunk(code_file, seg_text, stype, name, parent, s_line, e_line)
                )
            else:
                chunks.extend(
                    self._split_lines_to_budget(code_file, seg_lines, s_line, stype, name, parent)
                )

        return chunks
