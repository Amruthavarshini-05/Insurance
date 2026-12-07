"""Document storage. Azure Blob Storage holds every document file (generated Markdown and uploaded originals);
the database keeps metadata, chunks and embeddings. Azurite emulates Blob Storage locally."""

from __future__ import annotations

import os
import threading
from typing import Protocol

from insurance_common.audit import log


class BlobStore(Protocol):
    container_name: str

    def put(self, name: str, data: bytes, content_type: str, metadata: dict | None = None) -> None: ...

    def get(self, name: str) -> bytes: ...

    def delete(self, name: str) -> None: ...


class MemoryBlobStore:
    """Tests and offline dev only: nothing survives a restart."""

    def __init__(self, container_name: str = "memory"):
        self.container_name = container_name
        self.blobs: dict[str, tuple[bytes, str, dict]] = {}

    def put(self, name, data, content_type, metadata=None):
        self.blobs[name] = (data, content_type, metadata or {})

    def get(self, name):
        if name not in self.blobs:
            raise FileNotFoundError(name)
        return self.blobs[name][0]

    def delete(self, name):
        self.blobs.pop(name, None)


class AzureBlobStore:
    def __init__(self, connection_string: str, container_name: str):
        from azure.storage.blob import BlobServiceClient

        self.container_name = container_name
        self._service = BlobServiceClient.from_connection_string(connection_string)
        self._container = self._service.get_container_client(container_name)
        self._ready = False
        self._lock = threading.Lock()

    def _ensure_container(self) -> None:
        if self._ready:
            return
        from azure.core.exceptions import ResourceExistsError

        with self._lock:
            if self._ready:
                return
            try:
                self._container.create_container()  # private by default: no public blob access
                log("blob.container_created", container=self.container_name)
            except ResourceExistsError:
                pass
            self._ready = True

    def put(self, name, data, content_type, metadata=None):
        from azure.storage.blob import ContentSettings

        self._ensure_container()
        self._container.upload_blob(
            name,
            data,
            overwrite=True,
            content_settings=ContentSettings(content_type=content_type),
            metadata={k: str(v) for k, v in (metadata or {}).items() if v is not None},
        )

    def get(self, name):
        from azure.core.exceptions import ResourceNotFoundError

        self._ensure_container()
        try:
            return self._container.download_blob(name).readall()
        except ResourceNotFoundError as exc:
            raise FileNotFoundError(name) from exc

    def delete(self, name):
        from azure.core.exceptions import ResourceNotFoundError

        self._ensure_container()
        try:
            self._container.delete_blob(name)
        except ResourceNotFoundError:
            pass


def build_blob_store() -> BlobStore:
    container = os.getenv("AZURE_STORAGE_CONTAINER", "insurance-documents")
    if os.getenv("BLOB_STORE", "azure") == "memory":
        return MemoryBlobStore(container)
    conn = os.getenv("AZURE_STORAGE_CONNECTION_STRING")
    if not conn:
        raise RuntimeError("AZURE_STORAGE_CONNECTION_STRING is required (or BLOB_STORE=memory for offline dev)")
    return AzureBlobStore(conn, container)
