import re

from app.repositories.chunk_config import (
    MAX_CHUNK_TOKENS,
    estimate_tokens,
    format_embedding_text,
)
from app.repositories.models import CodeChunk


MD_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
RST_UNDERLINE_RE = re.compile(r"^([=\-~^\"`#*+])\1{2,}\s*$")


class HeadingChunker:

    def __init__(self, max_tokens: int = MAX_CHUNK_TOKENS):
        self.max_tokens = max_tokens

    def _make_chunk(
        self,
        code_file,
        content: str,
        name: str,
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
            ),
            path=code_file.path,
            language=code_file.language,
            structure_type="section",
            name=name,
            parent=None,
            start_line=start_line,
            end_line=end_line,
        )

    def create_chunks(self, code_file) -> list[CodeChunk]:
        if not code_file.content.strip():
            return []

        lines = code_file.content.splitlines()
        sections: list[tuple[str, int, int]] = []
        current_title = code_file.path.name
        section_start = 1

        idx = 0
        while idx < len(lines):
            line = lines[idx]
            md_match = MD_HEADING_RE.match(line)
            if code_file.language == "markdown" and md_match:
                if idx + 1 > section_start:
                    sections.append((current_title, section_start, idx))
                current_title = md_match.group(2).strip()
                section_start = idx + 1
                idx += 1
                continue

            if (
                code_file.language == "restructuredtext"
                and idx + 1 < len(lines)
                and line.strip()
                and RST_UNDERLINE_RE.match(lines[idx + 1])
            ):
                if idx + 1 > section_start:
                    sections.append((current_title, section_start, idx))
                current_title = line.strip()
                section_start = idx + 1
                idx += 2
                continue

            idx += 1

        sections.append((current_title, section_start, len(lines)))

        chunks: list[CodeChunk] = []
        for title, s_line, e_line in sections:
            sec_lines = lines[s_line - 1:e_line]
            sec_text = "\n".join(sec_lines)
            if not sec_text.strip():
                continue
            if estimate_tokens(sec_text) <= self.max_tokens:
                chunks.append(self._make_chunk(code_file, sec_text, title, s_line, e_line))
            else:
                buf: list[str] = []
                buf_start = s_line
                for offset, l in enumerate(sec_lines):
                    cand = "\n".join(buf + [l]) if buf else l
                    if buf and estimate_tokens(cand) > self.max_tokens:
                        chunks.append(
                            self._make_chunk(
                                code_file,
                                "\n".join(buf),
                                title,
                                buf_start,
                                buf_start + len(buf) - 1,
                            )
                        )
                        buf = [l]
                        buf_start = s_line + offset
                    else:
                        buf.append(l)
                if buf:
                    chunks.append(
                        self._make_chunk(
                            code_file,
                            "\n".join(buf),
                            title,
                            buf_start,
                            buf_start + len(buf) - 1,
                        )
                    )
        return chunks
