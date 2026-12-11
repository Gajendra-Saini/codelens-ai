# This file tracks which files have been indexed
# and detects whether a file has changed since the last index.


from app.indexing.metadata import IndexMetadataStore


class Indexer:

    def __init__(
        self,
        metadata_store: IndexMetadataStore | None = None,
    ):

        self.metadata_store = (
            metadata_store
            or IndexMetadataStore()
        )

    def calculate_file_hash(
        self,
        content: str,
    ) -> str:

        import hashlib

        return hashlib.sha256(
            content.encode("utf-8")
        ).hexdigest()

    def should_index(
        self,
        repository_id: str,
        file_path: str,
        content: str,
        chunker_version: str | None = None,
        embedding_model: str | None = None,
    ) -> bool:

        metadata = self.metadata_store.load()

        repository = metadata.get(
            "repositories",
            {}
        ).get(
            repository_id,
            {}
        )

        file_metadata = repository.get(
            "files",
            {}
        ).get(
            file_path
        )

        if file_metadata is None:
            return True

        current_hash = self.calculate_file_hash(
            content
        )

        stored_hash = file_metadata.get(
            "hash"
        )

        if current_hash != stored_hash:
            return True

        if (
            chunker_version is not None
            and file_metadata.get("chunker_version") != chunker_version
        ):
            return True

        if (
            embedding_model is not None
            and file_metadata.get("embedding_model") != embedding_model
        ):
            return True

        return False

    def mark_indexed(
        self,
        repository_id: str,
        file_path: str,
        content: str,
        chunker_version: str | None = None,
        embedding_model: str | None = None,
    ):

        file_entry = {
            "hash": self.calculate_file_hash(
                content
            ),
            "indexed": True,
        }

        if chunker_version is not None:
            file_entry["chunker_version"] = chunker_version

        if embedding_model is not None:
            file_entry["embedding_model"] = embedding_model

        self.metadata_store.set_file(
            repository_id=repository_id,
            file_path=file_path,
            file_entry=file_entry,
        )