from pathlib import Path
from uuid import uuid4

import pytest

from app.repositories.chunk_config import MAX_CHUNK_TOKENS, estimate_tokens
from app.repositories.chunker_router import ChunkerRouter
from app.repositories.models import CodeFile


def _make_file(path: str, language: str, content: str) -> CodeFile:
    return CodeFile(
        repository_id=uuid4(),
        path=Path(path),
        language=language,
        content=content,
        size=len(content.encode("utf-8")),
    )


LANGUAGE_FIXTURES = [
    ("app.py", "python", "def greet(name):\n    return name\n\nclass User:\n    def id(self):\n        return 1\n", "greet", "User"),
    ("app.js", "javascript", "function greet(name) { return name; }\nclass User { id() { return 1; } }\n", "greet", "User"),
    ("app.ts", "typescript", "function greet(name: string): string { return name; }\nclass User { id(): number { return 1; } }\n", "greet", "User"),
    ("app.tsx", "tsx", "function Greet() { return <div />; }\nclass User { id() { return 1; } }\n", "Greet", "User"),
    ("App.java", "java", "class User {\n    int id() { return 1; }\n}\n", "User", "User"),
    ("main.go", "go", "package main\nfunc greet() int { return 1 }\ntype User struct { ID int }\n", "greet", "User"),
    ("lib.rs", "rust", "fn greet() -> i32 { 1 }\nstruct User { id: i32 }\n", "greet", "User"),
    ("main.c", "c", "struct User { int id; };\nint greet(void) { return 1; }\n", "greet", "User"),
    ("main.cpp", "cpp", "class User { public: int id() { return 1; } };\nint greet() { return 1; }\n", "greet", "User"),
    ("App.cs", "csharp", "class User { public int Id() { return 1; } }\n", "User", "User"),
    ("app.rb", "ruby", "def greet\n  1\nend\nclass User\n  def id\n    1\n  end\nend\n", "greet", "User"),
    ("app.php", "php", "<?php\nfunction greet() { return 1; }\nclass User { public function id() { return 1; } }\n", "greet", "User"),
    ("App.kt", "kotlin", "fun greet(): Int { return 1 }\nclass User { fun id(): Int { return 1 } }\n", "greet", "User"),
    ("App.swift", "swift", "func greet() -> Int { return 1 }\nclass User { func id() -> Int { return 1 } }\n", "greet", "User"),
]


@pytest.mark.parametrize(
    "path,language,content,fn_name,cls_name",
    LANGUAGE_FIXTURES,
    ids=[f[1] for f in LANGUAGE_FIXTURES],
)
def test_ast_chunker_extracts_symbols_and_line_ranges(
    path, language, content, fn_name, cls_name
):
    router = ChunkerRouter()
    cf = _make_file(path, language, content)
    chunks = router.create_chunks(cf)

    assert len(chunks) >= 1
    names = {c.name for c in chunks}
    assert fn_name in names or cls_name in names
    assert all(c.start_line >= 1 and c.end_line >= c.start_line for c in chunks)
    assert all(c.language == language for c in chunks)
    assert all(c.embedding_text and c.embedding_text.startswith(f"{path} | {language} |") for c in chunks)
    assert all(estimate_tokens(c.content) <= MAX_CHUNK_TOKENS for c in chunks)

    covered = set()
    for c in chunks:
        covered.update(range(c.start_line, c.end_line + 1))
    non_empty_lines = {
        idx for idx, line in enumerate(content.splitlines(), start=1) if line.strip()
    }
    assert non_empty_lines.issubset(covered)


def test_markdown_and_rst_heading_chunking():
    router = ChunkerRouter()
    md = _make_file("README.md", "markdown", "# Intro\nHello\n\n## Usage\nRun it\n")
    md_chunks = router.create_chunks(md)
    assert [c.name for c in md_chunks] == ["Intro", "Usage"]
    assert all(c.structure_type == "section" for c in md_chunks)

    rst = _make_file("docs.rst", "restructuredtext", "Intro\n=====\nHello\n\nUsage\n-----\nRun it\n")
    rst_chunks = router.create_chunks(rst)
    assert [c.name for c in rst_chunks] == ["Intro", "Usage"]


def test_syntax_error_falls_back_to_line_chunker():
    router = ChunkerRouter()
    broken = _make_file("broken.py", "python", "def broken(:\n    pass\n")
    chunks = router.create_chunks(broken)

    assert len(chunks) == 1
    assert chunks[0].structure_type == "lines"
    assert chunks[0].start_line == 1
    assert chunks[0].end_line == 2


def test_ast_chunking_is_deterministic_and_respects_token_limit():
    router = ChunkerRouter()
    big_fn = "def big():\n" + "\n".join(f"    x_{i} = {i}" for i in range(120)) + "\n"
    cf = _make_file("big.py", "python", big_fn)

    c1 = router.create_chunks(cf)
    c2 = router.create_chunks(cf)

    assert [c.model_dump() for c in c1] == [c.model_dump() for c in c2]
    assert len(c1) > 1
    assert all(estimate_tokens(c.content) <= MAX_CHUNK_TOKENS for c in c1)
