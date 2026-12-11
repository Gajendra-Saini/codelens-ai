from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

from app.indexing.repository_indexer import RepositoryIndexer
from app.repositories.models import CodeChunk, CodeFile


REPOSITORY_ID = str(uuid4())


def create_code_file(
    content="authentication logic",
    path="auth.txt",
):

    return CodeFile(
        repository_id=uuid4(),
        path=Path(path),
        language="text",
        content=content,
        size=len(content.encode("utf-8")),
    )


def create_chunk(
    content="authentication logic",
    path="auth.txt",
):

    return CodeChunk(
        content=content,
        path=Path(path),
        language="text",
        structure_type="text",
        name=Path(path).name,
        parent=None,
        start_line=0,
        end_line=0,
    )


def create_repository_indexer():

    indexer = Mock()
    chunker = Mock()
    embedding_service = Mock()
    embedding_service.model_name = "all-MiniLM-L6-v2"
    vector_store = Mock()

    indexer.metadata_store = Mock()

    repository_indexer = RepositoryIndexer(
        indexer=indexer,
        chunker=chunker,
        embedding_service=embedding_service,
        vector_store=vector_store,
    )

    return (
        repository_indexer,
        indexer,
        chunker,
        embedding_service,
        vector_store,
    )


def test_new_file_is_indexed():

    (
        repository_indexer,
        indexer,
        chunker,
        embedding_service,
        vector_store,
    ) = create_repository_indexer()

    code_file = create_code_file()

    indexer.should_index.return_value = True

    chunks = [
        create_chunk("authentication logic"),
        create_chunk("authorization logic"),
    ]

    chunker.create_chunks.return_value = chunks

    embedding_service.embed_texts.return_value = [
        [0.1, 0.2, 0.3],
        [0.4, 0.5, 0.6],
    ]

    result = repository_indexer.index_file(
        repository_id=REPOSITORY_ID,
        code_file=code_file,
    )

    assert result["status"] == "indexed"
    assert result["path"] == "auth.txt"
    assert result["chunks"] == 2

    indexer.should_index.assert_called_once_with(
        repository_id=REPOSITORY_ID,
        file_path="auth.txt",
        content=code_file.content,
        embedding_model="all-MiniLM-L6-v2",
    )

    vector_store.delete_file.assert_not_called()

    chunker.create_chunks.assert_called_once_with(
        code_file
    )

    embedding_service.embed_texts.assert_called_once_with(
        [
            "authentication logic",
            "authorization logic",
        ]
    )

    vector_store.add_points.assert_called_once()
    vector_store.delete_stale_chunks.assert_called_once_with(
        repository_id=REPOSITORY_ID,
        file_path="auth.txt",
        keep_count=2,
    )

    indexer.mark_indexed.assert_called_once_with(
        repository_id=REPOSITORY_ID,
        file_path="auth.txt",
        content=code_file.content,
        embedding_model="all-MiniLM-L6-v2",
    )


def test_unchanged_file_is_skipped():

    (
        repository_indexer,
        indexer,
        chunker,
        embedding_service,
        vector_store,
    ) = create_repository_indexer()

    code_file = create_code_file()

    indexer.should_index.return_value = False

    result = repository_indexer.index_file(
        repository_id=REPOSITORY_ID,
        code_file=code_file,
    )

    assert result == {
        "status": "skipped",
        "path": "auth.txt",
    }

    chunker.create_chunks.assert_not_called()
    embedding_service.embed_texts.assert_not_called()
    vector_store.delete_file.assert_not_called()
    vector_store.add_points.assert_not_called()
    indexer.mark_indexed.assert_not_called()


def test_changed_file_deletes_old_vectors_before_indexing():

    (
        repository_indexer,
        indexer,
        chunker,
        embedding_service,
        vector_store,
    ) = create_repository_indexer()

    code_file = create_code_file(
        content="updated authentication logic"
    )

    indexer.should_index.return_value = True

    chunker.create_chunks.return_value = [
        create_chunk(
            "updated authentication logic"
        )
    ]

    embedding_service.embed_texts.return_value = [
        [0.1, 0.2, 0.3]
    ]

    call_order = []
    vector_store.add_points.side_effect = (
        lambda *args, **kwargs: call_order.append("add_points")
    )
    vector_store.delete_stale_chunks.side_effect = (
        lambda *args, **kwargs: call_order.append("delete_stale_chunks")
    )

    repository_indexer.index_file(
        repository_id=REPOSITORY_ID,
        code_file=code_file,
    )

    vector_store.delete_file.assert_not_called()
    assert call_order == ["add_points", "delete_stale_chunks"]
    vector_store.delete_stale_chunks.assert_called_once_with(
        repository_id=REPOSITORY_ID,
        file_path="auth.txt",
        keep_count=1,
    )


def test_point_payload_contains_chunk_information():

    (
        repository_indexer,
        indexer,
        chunker,
        embedding_service,
        vector_store,
    ) = create_repository_indexer()

    code_file = create_code_file()

    indexer.should_index.return_value = True

    chunker.create_chunks.return_value = [
        create_chunk(
            "authentication logic"
        )
    ]

    embedding_service.embed_texts.return_value = [
        [0.1, 0.2, 0.3]
    ]

    repository_indexer.index_file(
        repository_id=REPOSITORY_ID,
        code_file=code_file,
    )

    points = vector_store.add_points.call_args.args[0]

    assert len(points) == 1

    payload = points[0].payload

    assert payload["repository_id"] == REPOSITORY_ID
    assert payload["path"] == "auth.txt"
    assert payload["content"] == "authentication logic"
    assert payload["language"] == "text"
    assert payload["structure_type"] == "text"
    assert payload["name"] == "auth.txt"
    assert payload["chunk_index"] == 0


def test_multiple_chunks_get_unique_point_ids():

    (
        repository_indexer,
        indexer,
        chunker,
        embedding_service,
        vector_store,
    ) = create_repository_indexer()

    code_file = create_code_file()

    indexer.should_index.return_value = True

    chunker.create_chunks.return_value = [
        create_chunk("first chunk"),
        create_chunk("second chunk"),
        create_chunk("third chunk"),
    ]

    embedding_service.embed_texts.return_value = [
        [0.1, 0.2, 0.3],
        [0.4, 0.5, 0.6],
        [0.7, 0.8, 0.9],
    ]

    repository_indexer.index_file(
        repository_id=REPOSITORY_ID,
        code_file=code_file,
    )

    points = vector_store.add_points.call_args.args[0]

    point_ids = [
        point.id
        for point in points
    ]

    assert len(point_ids) == 3
    assert len(set(point_ids)) == 3


def test_empty_chunks_do_not_create_vectors():

    (
        repository_indexer,
        indexer,
        chunker,
        embedding_service,
        vector_store,
    ) = create_repository_indexer()

    code_file = create_code_file(
        content=""
    )

    indexer.should_index.return_value = True

    chunker.create_chunks.return_value = []

    embedding_service.embed_texts.return_value = []

    result = repository_indexer.index_file(
        repository_id=REPOSITORY_ID,
        code_file=code_file,
    )

    assert result["status"] == "indexed"
    assert result["chunks"] == 0

    
    embedding_service.embed_texts.assert_not_called()
    vector_store.add_points.assert_not_called()
    vector_store.delete_stale_chunks.assert_called_once_with(
        repository_id=REPOSITORY_ID,
        file_path="auth.txt",
        keep_count=0,
    )
    indexer.mark_indexed.assert_called_once()


def test_deleted_files_are_removed():

    (
        repository_indexer,
        indexer,
        chunker,
        embedding_service,
        vector_store,
    ) = create_repository_indexer()

    indexer.metadata_store.load.return_value = {
        "repositories": {
            REPOSITORY_ID: {
                "files": {
                    "auth.txt": {
                        "hash": "abc",
                        "indexed": True,
                    },
                    "payment.txt": {
                        "hash": "def",
                        "indexed": True,
                    },
                    "old.txt": {
                        "hash": "xyz",
                        "indexed": True,
                    },
                }
            }
        }
    }

    current_file_paths = {
        "auth.txt",
        "payment.txt",
    }

    deleted_files = repository_indexer.remove_deleted_files(
        repository_id=REPOSITORY_ID,
        current_file_paths=current_file_paths,
    )

    assert deleted_files == {"old.txt"}

    vector_store.delete_file.assert_called_once_with(
        repository_id=REPOSITORY_ID,
        file_path="old.txt",
    )

    indexer.metadata_store.remove_file.assert_called_once_with(
        repository_id=REPOSITORY_ID,
        file_path="old.txt",
    )


def test_embed_texts_failure_preserves_old_vectors_and_metadata():
    import pytest

    (
        repository_indexer,
        indexer,
        chunker,
        embedding_service,
        vector_store,
    ) = create_repository_indexer()

    code_file = create_code_file(content="new content")
    indexer.should_index.return_value = True
    chunker.create_chunks.return_value = [create_chunk("new content")]
    embedding_service.embed_texts.side_effect = RuntimeError("embed failed")

    with pytest.raises(RuntimeError, match="embed failed"):
        repository_indexer.index_file(
            repository_id=REPOSITORY_ID,
            code_file=code_file,
        )

    vector_store.delete_file.assert_not_called()
    vector_store.delete_stale_chunks.assert_not_called()
    vector_store.add_points.assert_not_called()
    indexer.mark_indexed.assert_not_called()


def test_add_points_failure_preserves_old_vectors_and_metadata():
    import pytest

    (
        repository_indexer,
        indexer,
        chunker,
        embedding_service,
        vector_store,
    ) = create_repository_indexer()

    code_file = create_code_file(content="new content")
    indexer.should_index.return_value = True
    chunker.create_chunks.return_value = [create_chunk("new content")]
    embedding_service.embed_texts.return_value = [[0.1, 0.2, 0.3]]
    vector_store.add_points.side_effect = RuntimeError("qdrant down")

    with pytest.raises(RuntimeError, match="qdrant down"):
        repository_indexer.index_file(
            repository_id=REPOSITORY_ID,
            code_file=code_file,
        )

    vector_store.delete_file.assert_not_called()
    vector_store.delete_stale_chunks.assert_not_called()
    indexer.mark_indexed.assert_not_called()


def test_midway_failure_keeps_old_vectors_and_metadata_in_stateful_store(tmp_path):
    import pytest
    from app.indexing.indexer import Indexer
    from app.indexing.metadata import IndexMetadataStore
    from app.repositories.text_chunker import TextChunker

    class FakeEmbeddingService:
        model_name = "all-MiniLM-L6-v2"

        def __init__(self):
            self.should_fail = False

        def embed_texts(self, texts):
            if self.should_fail:
                raise RuntimeError("embed failed")
            return [[0.1, 0.2, 0.3] for _ in texts]

    class FakeVectorStore:
        def __init__(self):
            self.points = []
            self.fail_add = False

        def delete_stale_chunks(self, repository_id: str, file_path: str, keep_count: int):
            self.points = [
                p
                for p in self.points
                if not (
                    p.payload["repository_id"] == repository_id
                    and p.payload["path"] == file_path
                    and p.payload["chunk_index"] >= keep_count
                )
            ]

        def add_points(self, points):
            if self.fail_add:
                raise RuntimeError("upsert failed")
            by_id = {p.id: p for p in self.points}
            for p in points:
                by_id[p.id] = p
            self.points = list(by_id.values())

    metadata_store = IndexMetadataStore(metadata_path=tmp_path / "meta.json")
    indexer = Indexer(metadata_store=metadata_store)
    embedding_service = FakeEmbeddingService()
    vector_store = FakeVectorStore()
    repo_indexer = RepositoryIndexer(
        indexer=indexer,
        chunker=TextChunker(),
        embedding_service=embedding_service,
        vector_store=vector_store,
    )

    v1_file = create_code_file(content="old v1 content")
    repo_indexer.index_file(repository_id=REPOSITORY_ID, code_file=v1_file)
    old_contents = [p.payload["content"] for p in vector_store.points]
    old_meta = metadata_store.load()
    assert old_contents == ["old v1 content"]

    v2_file = create_code_file(content="new v2 content")

    # 1. embed_texts raises -> old chunks and metadata stay intact
    embedding_service.should_fail = True
    with pytest.raises(RuntimeError, match="embed failed"):
        repo_indexer.index_file(repository_id=REPOSITORY_ID, code_file=v2_file)
    assert [p.payload["content"] for p in vector_store.points] == old_contents
    assert metadata_store.load() == old_meta

    # 2. add_points raises -> old chunks and metadata stay intact
    embedding_service.should_fail = False
    vector_store.fail_add = True
    with pytest.raises(RuntimeError, match="upsert failed"):
        repo_indexer.index_file(repository_id=REPOSITORY_ID, code_file=v2_file)
    assert [p.payload["content"] for p in vector_store.points] == old_contents
    assert metadata_store.load() == old_meta