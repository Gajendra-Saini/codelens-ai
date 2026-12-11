# This file handles line-based chunking for repository files.
# It splits files into overlapping line windows that can be embedded and retrieved.

from app.repositories.models import CodeChunk


CHUNK_LINES = 40
OVERLAP_LINES = 5
CHUNKER_VERSION = "v2-lines-40-5"


class TextChunker:

    VERSION = CHUNKER_VERSION

    def __init__(
        self,
        chunk_lines: int = CHUNK_LINES,
        overlap_lines: int = OVERLAP_LINES,
    ):
        self.chunk_lines = chunk_lines
        self.overlap_lines = overlap_lines

    def create_chunks(self, code_file):

        if not code_file.content.strip():
            return []

        lines = code_file.content.splitlines()
        total_lines = len(lines)
        step = max(1, self.chunk_lines - self.overlap_lines)

        chunks = []
        start = 0

        while start < total_lines:
            end = min(start + self.chunk_lines, total_lines)
            chunk_content = "\n".join(lines[start:end])

            chunks.append(
                CodeChunk(
                    content=chunk_content,
                    path=code_file.path,
                    language=code_file.language,
                    structure_type="lines",
                    name=code_file.path.name,
                    parent=None,
                    start_line=start + 1,
                    end_line=end,
                )
            )

            if end >= total_lines:
                break

            start += step

        return chunks