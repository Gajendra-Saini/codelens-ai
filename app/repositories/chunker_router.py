from app.repositories.ast_chunker import TreeSitterChunker
from app.repositories.chunk_config import (
    HEADING_LANGUAGES,
    TREE_SITTER_LANGUAGES,
    format_embedding_text,
)
from app.repositories.heading_chunker import HeadingChunker
from app.repositories.text_chunker import TextChunker


CHUNKER_VERSION = "v3-ast-headings-lines"


class ChunkerRouter:

    VERSION = CHUNKER_VERSION

    def __init__(self):
        self.ast_chunker = TreeSitterChunker()
        self.heading_chunker = HeadingChunker()
        self.fallback_chunker = TextChunker()

    def _ensure_embedding_text(self, code_file, chunks):
        for chunk in chunks:
            if chunk.embedding_text is None:
                chunk.embedding_text = format_embedding_text(
                    str(code_file.path),
                    code_file.language,
                    chunk.name,
                    chunk.content,
                    parent=chunk.parent,
                )
        return chunks

    def create_chunks(self, code_file):
        if code_file.language in TREE_SITTER_LANGUAGES:
            chunks = self.ast_chunker.create_chunks(code_file)
            if chunks is not None:
                return chunks

        if code_file.language in HEADING_LANGUAGES:
            chunks = self.heading_chunker.create_chunks(code_file)
            if chunks is not None:
                return chunks

        chunks = self.fallback_chunker.create_chunks(code_file)
        return self._ensure_embedding_text(code_file, chunks)
