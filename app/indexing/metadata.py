# This file manages the index metadata stored in index_metadata.json.
# It reads, writes, and removes file metadata used for incremental indexing.

import json
import logging
import os
from pathlib import Path
import tempfile
import threading
import time


logger = logging.getLogger(__name__)


class IndexMetadataStore:

    def __init__(
        self,
        metadata_path: str = "storage/index_metadata.json",
    ):
        self.metadata_path = Path(
            metadata_path
        )

        self.metadata_path.parent.mkdir(
            parents=True,
            exist_ok=True,
        )

        self._lock = threading.Lock()

    def _load_unlocked(self) -> dict:
        if not self.metadata_path.exists():
            return {}

        try:
            return json.loads(
                self.metadata_path.read_text(
                    encoding="utf-8"
                )
            )
        except json.JSONDecodeError:
            corrupt_path = self.metadata_path.with_name(
                f"{self.metadata_path.name}.corrupt-{int(time.time())}"
            )
            try:
                os.replace(self.metadata_path, corrupt_path)
            except OSError:
                pass
            logger.warning(
                "Corrupt index metadata at %s; renamed to %s. "
                "Deleted-file cleanup can't run for that run.",
                self.metadata_path,
                corrupt_path,
            )
            return {}

    def _save_unlocked(
        self,
        metadata: dict,
    ):
        payload = json.dumps(
            metadata,
            indent=2,
        )
        fd, tmp_name = tempfile.mkstemp(
            dir=self.metadata_path.parent,
            prefix=f".{self.metadata_path.name}.",
            suffix=".tmp",
        )
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, self.metadata_path)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise

    def load(self) -> dict:
        with self._lock:
            return self._load_unlocked()

    def save(
        self,
        metadata: dict,
    ):
        with self._lock:
            self._save_unlocked(metadata)

    def set_file(
        self,
        repository_id: str,
        file_path: str,
        file_entry: dict,
    ):
        with self._lock:
            metadata = self._load_unlocked()

            repositories = metadata.setdefault(
                "repositories",
                {},
            )
            repository = repositories.setdefault(
                repository_id,
                {},
            )
            files = repository.setdefault(
                "files",
                {},
            )
            files[file_path] = file_entry

            self._save_unlocked(metadata)

    def remove_file(
        self,
        repository_id: str,
        file_path: str,
    ):
        with self._lock:
            metadata = self._load_unlocked()

            repository = metadata.get(
                "repositories",
                {},
            ).get(
                repository_id
            )

            if repository is None:
                return

            files = repository.get(
                "files",
                {},
            )

            files.pop(
                file_path,
                None,
            )

            self._save_unlocked(metadata)
