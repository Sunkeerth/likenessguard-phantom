"""
Vector database (Qdrant) for enrolled face templates.

Each point = one FaceTemplate. Payload holds the owner's user_id so a search
hit tells us *who* the face belongs to. Cosine distance, 512 dims.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from qdrant_client import QdrantClient
from qdrant_client.http import models as qm

from ..config import settings
from .face_engine import EMBEDDING_DIM


@dataclass
class Match:
    """A search hit: which enrolled person, and how similar (cosine, -1..1)."""

    user_id: str
    template_id: str
    score: float


class FaceVectorStore:
    """Thin wrapper over Qdrant with the operations LikenessGuard needs."""

    def __init__(self, client: QdrantClient, collection: str, server_mode: bool = False) -> None:
        """Bind to `collection`, creating it on first use."""
        self.client = client
        self.collection = collection
        self._server_mode = server_mode
        self._ensure_collection()

    def _ensure_collection(self) -> None:
        """Create the collection + user_id payload index if missing (idempotent)."""
        if not self.client.collection_exists(self.collection):
            self.client.create_collection(
                self.collection,
                vectors_config=qm.VectorParams(size=EMBEDDING_DIM, distance=qm.Distance.COSINE),
            )
            # Payload indexes are only functional in Qdrant server mode; skip for
            # in-process storage (:memory: / path:) to avoid a spurious UserWarning.
            if self._server_mode:
                self.client.create_payload_index(self.collection, "user_id", qm.PayloadSchemaType.KEYWORD)

    def add(self, template_id: str, user_id: str, embedding: np.ndarray) -> None:
        """Store one face template for `user_id`."""
        self.client.upsert(
            self.collection,
            points=[qm.PointStruct(id=template_id, vector=embedding.tolist(), payload={"user_id": user_id})],
        )

    def search(self, embedding: np.ndarray, threshold: float, limit: int = 5) -> list[Match]:
        """Return enrolled templates with similarity >= threshold, best first."""
        res = self.client.query_points(
            self.collection, query=embedding.tolist(), limit=limit, score_threshold=threshold
        )
        return [Match(p.payload["user_id"], str(p.id), float(p.score)) for p in res.points]

    def delete_user(self, user_id: str) -> None:
        """Erase every template of a user (right-to-erasure under DPDP / GDPR)."""
        self.client.delete(
            self.collection,
            points_selector=qm.FilterSelector(
                filter=qm.Filter(must=[qm.FieldCondition(key="user_id", match=qm.MatchValue(value=user_id))])
            ),
        )


@lru_cache
def get_vector_store() -> FaceVectorStore:
    """Process-wide store.

    QDRANT_URL forms:
      :memory:          in-process, lost on restart (tests)
      path:./qdrant     in-process, saved to disk (local dev, single API process)
      http://host:6333  Qdrant server (production / docker compose)
    """
    if settings.qdrant_url == ":memory:":
        client = QdrantClient(location=":memory:")
        server_mode = False
    elif settings.qdrant_url.startswith("path:"):
        client = QdrantClient(path=settings.qdrant_url[len("path:"):])
        server_mode = False
    else:
        client = QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key)
        server_mode = True
    return FaceVectorStore(client, settings.qdrant_collection, server_mode=server_mode)
