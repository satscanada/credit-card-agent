"""POST /api/upload — CSV ingestion endpoint."""
import logging

from fastapi import APIRouter, HTTPException, UploadFile

from src.api.schemas import UploadResponse
from src.core.database import AsyncSessionLocal
from src.ingestion.csv_parser import parse_csv
from src.ingestion.ingestor import ingest_transactions

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/upload", response_model=UploadResponse)
async def upload_csv(file: UploadFile) -> UploadResponse:
    """Accept a CSV file, validate it, embed descriptions, and persist to DB."""
    if not file.filename or not file.filename.endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only .csv files are accepted")

    raw = await file.read()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(status_code=400, detail="File must be UTF-8 encoded")

    result = parse_csv(text)

    if result.errors:
        raise HTTPException(
            status_code=422,
            detail={"message": "CSV validation failed", "errors": result.errors},
        )

    if not result.transactions:
        raise HTTPException(status_code=422, detail="CSV contains no valid data rows")

    async with AsyncSessionLocal() as session:
        summary = await ingest_transactions(session, result.transactions)
        await session.commit()

    logger.info("Uploaded %d rows (upload_id=%s)", summary["row_count"], summary["upload_id"])
    return UploadResponse(
        upload_id=summary["upload_id"],
        row_count=summary["row_count"],
        errors=[],
    )
