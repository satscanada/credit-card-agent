import asyncio
import logging
import sys
import uuid
from pathlib import Path

from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.models import Transaction
from src.ingestion.csv_parser import TransactionCreate, parse_csv
from src.ingestion.embedder import batch_embed

logger = logging.getLogger(__name__)


async def ingest_transactions(
    session: AsyncSession,
    rows: list[TransactionCreate],
) -> dict:
    """Embed and bulk-insert a validated batch of transactions.

    Returns: {upload_id, row_count}
    """
    upload_id = uuid.uuid4()
    descriptions = [row.description for row in rows]

    logger.info("Embedding %d descriptions (upload_id=%s)", len(descriptions), upload_id)
    embeddings = batch_embed(descriptions)

    records = [
        {
            "bank_name": row.bank_name,
            "card_type": row.card_type,
            "date": row.date,
            "amount": row.amount,
            "description": row.description,
            "embedding": embedding,
            "upload_id": upload_id,
        }
        for row, embedding in zip(rows, embeddings)
    ]

    await session.execute(insert(Transaction).values(records))
    await session.flush()

    logger.info("Inserted %d transactions (upload_id=%s)", len(records), upload_id)
    return {"upload_id": str(upload_id), "row_count": len(records)}


async def _run_cli(csv_path: str) -> None:
    from src.core.database import AsyncSessionLocal

    content = Path(csv_path).read_text(encoding="utf-8")
    result = parse_csv(content)

    if result.errors:
        print(f"CSV validation failed ({len(result.errors)} error(s)):")
        for err in result.errors:
            print(f"  row {err['row']}: {err['error']}")
        sys.exit(1)

    async with AsyncSessionLocal() as session:
        summary = await ingest_transactions(session, result.transactions)
        await session.commit()

    print(f"OK — upload_id={summary['upload_id']}  rows={summary['row_count']}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if len(sys.argv) != 2:
        print("Usage: uv run python -m src.ingestion.ingestor <path/to/file.csv>")
        sys.exit(1)
    asyncio.run(_run_cli(sys.argv[1]))
