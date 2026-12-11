import uuid

import pytest
from qdrant_client.models import PointStruct

from app.vectorstore.qdrant import QdrantVectorStore


COLLECTION_NAME = f"test_codelens_{uuid.uuid4().hex}"


@pytest.fixture
def vector_store():

    store = QdrantVectorStore(
        collection_name=COLLECTION_NAME,
        vector_size=3,
    )

    yield store

    store.client.delete_collection(
        collection_name=COLLECTION_NAME
    )


def test_collection_is_created(vector_store):

    assert vector_store.client.collection_exists(
        collection_name=COLLECTION_NAME
    )


def test_add_points_and_search(vector_store):

    points = [
        PointStruct(
            id=str(uuid.uuid4()),
            vector=[1.0, 0.0, 0.0],
            payload={
                "repository_id": "repo-1",
                "path": "auth.txt",
                "content": "authentication logic",
            },
        ),
        PointStruct(
            id=str(uuid.uuid4()),
            vector=[0.0, 1.0, 0.0],
            payload={
                "repository_id": "repo-1",
                "path": "payment.txt",
                "content": "payment logic",
            },
        ),
    ]

    vector_store.add_points(points)

    results = vector_store.search(
        query_vector=points[0].vector,
        limit=1,
    )

    assert len(results) == 1
    assert results[0].payload["path"] == "auth.txt"


def test_search_respects_limit(vector_store):

    points = [
        PointStruct(
            id=str(uuid.uuid4()),
            vector=[1.0, 0.0, 0.0],
            payload={"path": "auth.txt"},
        ),
        PointStruct(
            id=str(uuid.uuid4()),
            vector=[0.9, 0.1, 0.0],
            payload={"path": "payment.txt"},
        ),
        PointStruct(
            id=str(uuid.uuid4()),
            vector=[0.8, 0.2, 0.0],
            payload={"path": "database.txt"},
        ),
    ]

    vector_store.add_points(points)

    results = vector_store.search(
        query_vector=points[0].vector,
        limit=2,
    )

    assert len(results) == 2


def test_search_filters_by_repository_id(vector_store):

    points = [
        PointStruct(
            id=str(uuid.uuid4()),
            vector=[1.0, 0.0, 0.0],
            payload={
                "repository_id": "repo-1",
                "path": "auth.py",
            },
        ),
        PointStruct(
            id=str(uuid.uuid4()),
            vector=[1.0, 0.0, 0.0],
            payload={
                "repository_id": "repo-2",
                "path": "other.py",
            },
        ),
    ]

    vector_store.add_points(points)

    results = vector_store.search(
        query_vector=[1.0, 0.0, 0.0],
        limit=5,
        repository_id="repo-1",
    )

    assert len(results) == 1
    assert results[0].payload["repository_id"] == "repo-1"
    assert results[0].payload["path"] == "auth.py"


def test_chunk_index_payload_index_created_on_existing_collection():
    from qdrant_client import QdrantClient
    from qdrant_client.models import Distance, VectorParams
    from app.core.config import settings

    col_name = f"test_codelens_idx_{uuid.uuid4().hex}"
    client = QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key)
    client.create_collection(
        collection_name=col_name,
        vectors_config=VectorParams(size=3, distance=Distance.COSINE),
    )

    try:
        store = QdrantVectorStore(collection_name=col_name, vector_size=3)
        info = store.client.get_collection(collection_name=col_name)
        assert "chunk_index" in (info.payload_schema or {})
    finally:
        client.delete_collection(collection_name=col_name)


def test_delete_stale_chunks_removes_tail_and_keeps_prefix(vector_store):
    points = [
        PointStruct(
            id=str(uuid.uuid5(uuid.UUID("11111111-1111-1111-1111-111111111111"), f"app.py:{idx}")),
            vector=[1.0, 0.0, 0.0],
            payload={
                "repository_id": "repo-1",
                "path": "app.py",
                "chunk_index": idx,
            },
        )
        for idx in range(3)
    ]
    vector_store.add_points(points)

    vector_store.delete_stale_chunks(
        repository_id="repo-1",
        file_path="app.py",
        keep_count=2,
    )

    remaining = vector_store.search(
        query_vector=[1.0, 0.0, 0.0],
        limit=10,
        repository_id="repo-1",
    )
    remaining_indices = sorted(p.payload["chunk_index"] for p in remaining)
    assert remaining_indices == [0, 1]


def test_delete_file_removes_matching_points(vector_store):

    points = [
        PointStruct(
            id=str(uuid.uuid4()),
            vector=[1.0, 0.0, 0.0],
            payload={
                "repository_id": "repo-1",
                "path": "auth.txt",
            },
        ),
        PointStruct(
            id=str(uuid.uuid4()),
            vector=[0.0, 1.0, 0.0],
            payload={
                "repository_id": "repo-1",
                "path": "payment.txt",
            },
        ),
        PointStruct(
            id=str(uuid.uuid4()),
            vector=[0.0, 0.0, 1.0],
            payload={
                "repository_id": "repo-2",
                "path": "auth.txt",
            },
        ),
    ]

    vector_store.add_points(points)

    vector_store.delete_file(
        repository_id="repo-1",
        file_path="auth.txt",
    )

    results = vector_store.search(
        query_vector=[1.0, 0.0, 0.0],
        limit=10,
    )

    remaining = [
        result.payload
        for result in results
    ]

    assert not any(
        payload["repository_id"] == "repo-1"
        and payload["path"] == "auth.txt"
        for payload in remaining
    )

    assert any(
        payload["repository_id"] == "repo-1"
        and payload["path"] == "payment.txt"
        for payload in remaining
    )

    assert any(
        payload["repository_id"] == "repo-2"
        and payload["path"] == "auth.txt"
        for payload in remaining
    )