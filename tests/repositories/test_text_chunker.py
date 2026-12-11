from pathlib import Path
from uuid import uuid4

from app.repositories.models import CodeFile
from app.repositories.text_chunker import TextChunker


def create_code_file(
    content: str,
    path: str = "auth.py",
    language: str = "python",
) -> CodeFile:

    return CodeFile(
        repository_id=uuid4(),
        path=Path(path),
        language=language,
        content=content,
        size=len(content.encode("utf-8")),
    )


def _lines(count: int) -> str:
    return "\n".join(f"line {i}" for i in range(1, count + 1))


def test_empty_file_creates_no_chunks():
    code_file = create_code_file("")
    chunks = TextChunker().create_chunks(code_file)
    assert chunks == []


def test_file_under_40_lines_creates_one_chunk():
    code_file = create_code_file(_lines(15))
    chunks = TextChunker().create_chunks(code_file)

    assert len(chunks) == 1
    assert chunks[0].start_line == 1
    assert chunks[0].end_line == 15
    assert chunks[0].language == "python"
    assert chunks[0].path == Path("auth.py")


def test_exactly_40_lines_creates_one_chunk_no_duplicate():
    code_file = create_code_file(_lines(40))
    chunks = TextChunker().create_chunks(code_file)

    assert len(chunks) == 1
    assert chunks[0].start_line == 1
    assert chunks[0].end_line == 40


def test_41_lines_creates_two_overlapping_chunks():
    code_file = create_code_file(_lines(41))
    chunks = TextChunker().create_chunks(code_file)

    assert len(chunks) == 2
    assert (chunks[0].start_line, chunks[0].end_line) == (1, 40)
    assert (chunks[1].start_line, chunks[1].end_line) == (36, 41)

    overlap = set(chunks[0].content.splitlines()) & set(
        chunks[1].content.splitlines()
    )
    assert len(overlap) == 5


def test_no_tiny_duplicate_last_chunk_at_boundary():
    code_file = create_code_file(_lines(75))
    chunks = TextChunker().create_chunks(code_file)

    assert len(chunks) == 2
    assert (chunks[0].start_line, chunks[0].end_line) == (1, 40)
    assert (chunks[1].start_line, chunks[1].end_line) == (36, 75)
