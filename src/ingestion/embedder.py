import logging

import voyageai

from src.core.config import settings

logger = logging.getLogger(__name__)

BATCH_SIZE = 128  # Voyage AI max per call; free tier: 300 RPM

_client: voyageai.Client | None = None


def _get_client() -> voyageai.Client:
    global _client
    if _client is None:
        _client = voyageai.Client(api_key=settings.voyage_ai_api_key)
    return _client


def embed_transaction(description: str) -> list[float]:
    """Embed a single transaction description for storage (document type)."""
    result = _get_client().embed(
        [description],
        model=settings.voyage_model,
        input_type="document",
    )
    return result.embeddings[0]


def embed_query(query: str) -> list[float]:
    """Embed a natural language query for similarity search (query type)."""
    result = _get_client().embed(
        [query],
        model=settings.voyage_model,
        input_type="query",
    )
    return result.embeddings[0]


def batch_embed(descriptions: list[str]) -> list[list[float]]:
    """Embed a list of transaction descriptions in batches of 128.

    Always use this on CSV upload — never embed one-by-one in a loop.
    Free tier limit: 300 RPM. Batching keeps us well within that.
    """
    if not descriptions:
        return []

    all_embeddings: list[list[float]] = []
    client = _get_client()

    for start in range(0, len(descriptions), BATCH_SIZE):
        batch = descriptions[start : start + BATCH_SIZE]
        result = client.embed(batch, model=settings.voyage_model, input_type="document")
        all_embeddings.extend(result.embeddings)
        logger.debug("Embedded batch %d-%d / %d", start, start + len(batch), len(descriptions))

    logger.info("batch_embed: %d descriptions → %d embeddings", len(descriptions), len(all_embeddings))
    return all_embeddings
