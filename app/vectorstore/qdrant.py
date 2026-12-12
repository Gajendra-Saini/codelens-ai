# This file manages storage and retrieval of vector embeddings in Qdrant.
# It creates the collection, stores vectors with metadata, searches vectors,
# and removes vectors belonging to a specific file.

from qdrant_client import QdrantClient

from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PayloadSchemaType,
    PointStruct,
    Range,
    VectorParams,
)

from app.core.config import settings


class QdrantVectorStore:

    def __init__(
        self,
        collection_name: str = "codelens_chunks",
        vector_size: int = 384,
    ):
        self.collection_name = collection_name

        self.client = QdrantClient(
            url=settings.qdrant_url,
            api_key=settings.qdrant_api_key,
        )

        if not self.client.collection_exists(
            collection_name=self.collection_name
        ):
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=VectorParams(
                    size=vector_size,
                    distance=Distance.COSINE,
                ),
            )
        else:
            existing_info = self.client.get_collection(
                collection_name=self.collection_name
            )
            vectors_cfg = existing_info.config.params.vectors
            if hasattr(vectors_cfg, "size") and (
                vectors_cfg.size != vector_size
                or vectors_cfg.distance != Distance.COSINE
            ):
                raise ValueError(
                    f"Qdrant collection '{self.collection_name}' has "
                    f"size={vectors_cfg.size}, distance={vectors_cfg.distance}; "
                    f"expected size={vector_size}, distance={Distance.COSINE}."
                )

        # Create indexes for fields used in filtered operations.
        self.client.create_payload_index(
            collection_name=self.collection_name,
            field_name="repository_id",
            field_schema=PayloadSchemaType.KEYWORD,
        )

        self.client.create_payload_index(
            collection_name=self.collection_name,
            field_name="path",
            field_schema=PayloadSchemaType.KEYWORD,
        )

        info = self.client.get_collection(
            collection_name=self.collection_name
        )
        if "chunk_index" not in (info.payload_schema or {}):
            self.client.create_payload_index(
                collection_name=self.collection_name,
                field_name="chunk_index",
                field_schema=PayloadSchemaType.INTEGER,
            )

    def add_points(
        self,
        points: list[PointStruct],
    ):
        self.client.upsert(
            collection_name=self.collection_name,
            points=points,
        )

    def search(
        self,
        query_vector,
        limit: int = 5,
        repository_id: str | None = None,
    ):
        query = (
            query_vector.tolist()
            if hasattr(query_vector, "tolist")
            else query_vector
        )

        query_filter = None
        if repository_id is not None:
            query_filter = Filter(
                must=[
                    FieldCondition(
                        key="repository_id",
                        match=MatchValue(
                            value=str(repository_id)
                        ),
                    )
                ]
            )

        results = self.client.query_points(
            collection_name=self.collection_name,
            query=query,
            query_filter=query_filter,
            limit=limit,
        )

        return results.points

    def delete_stale_chunks(
        self,
        repository_id: str,
        file_path: str,
        keep_count: int,
    ):
        self.client.delete(
            collection_name=self.collection_name,
            points_selector=Filter(
                must=[
                    FieldCondition(
                        key="repository_id",
                        match=MatchValue(
                            value=repository_id
                        ),
                    ),
                    FieldCondition(
                        key="path",
                        match=MatchValue(
                            value=file_path
                        ),
                    ),
                    FieldCondition(
                        key="chunk_index",
                        range=Range(
                            gte=keep_count
                        ),
                    ),
                ]
            ),
        )

    def delete_file(
        self,
        repository_id: str,
        file_path: str,
    ):
        self.client.delete(
            collection_name=self.collection_name,
            points_selector=Filter(
                must=[
                    FieldCondition(
                        key="repository_id",
                        match=MatchValue(
                            value=repository_id
                        ),
                    ),
                    FieldCondition(
                        key="path",
                        match=MatchValue(
                            value=file_path
                        ),
                    ),
                ]
            ),
        )