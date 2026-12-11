from app.indexing.indexer import Indexer
from app.indexing.metadata import IndexMetadataStore


def create_indexer(tmp_path):

    metadata_store = IndexMetadataStore(
        metadata_path=tmp_path / "index_metadata.json"
    )

    return Indexer(
        metadata_store=metadata_store
    )


def test_calculate_file_hash_is_deterministic(tmp_path):

    indexer = create_indexer(tmp_path)

    content = "authentication logic"

    hash1 = indexer.calculate_file_hash(content)
    hash2 = indexer.calculate_file_hash(content)

    assert hash1 == hash2


def test_different_content_produces_different_hash(tmp_path):

    indexer = create_indexer(tmp_path)

    hash1 = indexer.calculate_file_hash(
        "authentication logic"
    )

    hash2 = indexer.calculate_file_hash(
        "payment logic"
    )

    assert hash1 != hash2


def test_new_file_should_be_indexed(tmp_path):

    indexer = create_indexer(tmp_path)

    should_index = indexer.should_index(
        repository_id="repo-1",
        file_path="auth.txt",
        content="authentication logic",
    )

    assert should_index is True


def test_unchanged_file_should_not_be_indexed(tmp_path):

    indexer = create_indexer(tmp_path)

    content = "authentication logic"

    indexer.mark_indexed(
        repository_id="repo-1",
        file_path="auth.txt",
        content=content,
    )

    should_index = indexer.should_index(
        repository_id="repo-1",
        file_path="auth.txt",
        content=content,
    )

    assert should_index is False


def test_changed_file_should_be_indexed(tmp_path):

    indexer = create_indexer(tmp_path)

    indexer.mark_indexed(
        repository_id="repo-1",
        file_path="auth.txt",
        content="old authentication logic",
    )

    should_index = indexer.should_index(
        repository_id="repo-1",
        file_path="auth.txt",
        content="new authentication logic",
    )

    assert should_index is True


def test_mark_indexed_stores_metadata(tmp_path):

    indexer = create_indexer(tmp_path)

    indexer.mark_indexed(
        repository_id="repo-1",
        file_path="auth.txt",
        content="authentication logic",
    )

    metadata = indexer.metadata_store.load()

    assert "repo-1" in metadata["repositories"]

    assert "auth.txt" in (
        metadata["repositories"]["repo-1"]["files"]
    )

    file_metadata = (
        metadata["repositories"]
        ["repo-1"]
        ["files"]
        ["auth.txt"]
    )

    assert file_metadata["hash"] == (
        indexer.calculate_file_hash(
            "authentication logic"
        )
    )

    assert file_metadata["indexed"] is True


def test_different_repositories_have_separate_metadata(tmp_path):

    indexer = create_indexer(tmp_path)

    indexer.mark_indexed(
        repository_id="repo-1",
        file_path="auth.txt",
        content="repo one authentication",
    )

    indexer.mark_indexed(
        repository_id="repo-2",
        file_path="auth.txt",
        content="repo two authentication",
    )

    metadata = indexer.metadata_store.load()

    assert "auth.txt" in (
        metadata["repositories"]["repo-1"]["files"]
    )

    assert "auth.txt" in (
        metadata["repositories"]["repo-2"]["files"]
    )

    assert (
        metadata["repositories"]["repo-1"]["files"]["auth.txt"]["hash"]
        !=
        metadata["repositories"]["repo-2"]["files"]["auth.txt"]["hash"]
    )


def test_should_index_when_chunker_version_changes(tmp_path):
    indexer = create_indexer(tmp_path)

    indexer.mark_indexed(
        repository_id="repo-1",
        file_path="auth.txt",
        content="same content",
        chunker_version="v1",
    )

    assert not indexer.should_index(
        repository_id="repo-1",
        file_path="auth.txt",
        content="same content",
        chunker_version="v1",
    )

    assert indexer.should_index(
        repository_id="repo-1",
        file_path="auth.txt",
        content="same content",
        chunker_version="v2-lines-40-5",
    )


def test_model_name_change_and_missing_model_trigger_reindex(tmp_path):
    indexer = create_indexer(tmp_path)

    # Legacy metadata without embedding_model should re-index
    indexer.mark_indexed(
        repository_id="repo-1",
        file_path="auth.txt",
        content="same content",
        chunker_version="v2-lines-40-5",
    )
    assert indexer.should_index(
        repository_id="repo-1",
        file_path="auth.txt",
        content="same content",
        chunker_version="v2-lines-40-5",
        embedding_model="all-MiniLM-L6-v2",
    )

    # Matching model skips; changed model re-indexes
    indexer.mark_indexed(
        repository_id="repo-1",
        file_path="auth.txt",
        content="same content",
        chunker_version="v2-lines-40-5",
        embedding_model="all-MiniLM-L6-v2",
    )
    assert not indexer.should_index(
        repository_id="repo-1",
        file_path="auth.txt",
        content="same content",
        chunker_version="v2-lines-40-5",
        embedding_model="all-MiniLM-L6-v2",
    )
    assert indexer.should_index(
        repository_id="repo-1",
        file_path="auth.txt",
        content="same content",
        chunker_version="v2-lines-40-5",
        embedding_model="bge-small-en-v1.5",
    )


def test_atomic_write_failure_preserves_existing_metadata(tmp_path, monkeypatch):
    import json
    import pytest

    store = IndexMetadataStore(metadata_path=tmp_path / "index_metadata.json")
    original = {"repositories": {"repo-1": {"files": {"a.py": {"hash": "123"}}}}}
    store.save(original)

    def fail_replace(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr("app.indexing.metadata.os.replace", fail_replace)

    with pytest.raises(OSError, match="disk full"):
        store.save({"repositories": {"repo-2": {"files": {}}}})

    assert json.loads(store.metadata_path.read_text(encoding="utf-8")) == original


def test_corrupt_json_is_renamed_logged_and_returns_empty(tmp_path, caplog):
    import logging

    meta_path = tmp_path / "index_metadata.json"
    meta_path.write_text("{corrupt json", encoding="utf-8")
    store = IndexMetadataStore(metadata_path=meta_path)

    with caplog.at_level(logging.WARNING):
        loaded = store.load()

    assert loaded == {}
    assert not meta_path.exists()
    corrupt_files = list(tmp_path.glob("index_metadata.json.corrupt-*"))
    assert len(corrupt_files) == 1
    assert "deleted-file cleanup" in caplog.text.lower()


def test_concurrent_metadata_updates_for_different_repos_both_survive(tmp_path):
    import threading

    store = IndexMetadataStore(metadata_path=tmp_path / "index_metadata.json")
    barrier = threading.Barrier(2, timeout=5)

    def write_repo(repo_id):
        barrier.wait()
        store.set_file(
            repository_id=repo_id,
            file_path="main.py",
            file_entry={"hash": f"hash-{repo_id}", "indexed": True},
        )

    t1 = threading.Thread(target=write_repo, args=("repo-1",))
    t2 = threading.Thread(target=write_repo, args=("repo-2",))
    t1.start()
    t2.start()
    t1.join(timeout=5)
    t2.join(timeout=5)

    data = store.load()
    assert "repo-1" in data["repositories"]
    assert "repo-2" in data["repositories"]


def test_remove_file_from_metadata(tmp_path):

    indexer = create_indexer(tmp_path)

    indexer.mark_indexed(
        repository_id="repo-1",
        file_path="auth.txt",
        content="authentication logic",
    )

    indexer.metadata_store.remove_file(
        repository_id="repo-1",
        file_path="auth.txt",
    )

    metadata = indexer.metadata_store.load()

    assert "auth.txt" not in (
        metadata["repositories"]["repo-1"]["files"]
    )


def test_remove_nonexistent_file_does_not_fail(tmp_path):

    indexer = create_indexer(tmp_path)

    indexer.metadata_store.remove_file(
        repository_id="repo-1",
        file_path="missing.txt",
    )