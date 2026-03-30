"""GET /api/transactions — list and detail endpoints."""
import logging
from datetime import date
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, select

from src.api.schemas import TransactionListResponse, TransactionOut
from src.core.database import AsyncSessionLocal
from src.core.models import Transaction

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/transactions", response_model=TransactionListResponse)
async def list_transactions(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    bank_name: Optional[str] = Query(default=None),
    date_from: Optional[str] = Query(default=None),
    date_to: Optional[str] = Query(default=None),
) -> TransactionListResponse:
    async with AsyncSessionLocal() as session:
        stmt = select(Transaction)
        count_stmt = select(func.count()).select_from(Transaction)

        if bank_name:
            stmt = stmt.where(Transaction.bank_name == bank_name)
            count_stmt = count_stmt.where(Transaction.bank_name == bank_name)
        if date_from:
            parsed_from = date.fromisoformat(date_from)
            stmt = stmt.where(Transaction.date >= parsed_from)
            count_stmt = count_stmt.where(Transaction.date >= parsed_from)
        if date_to:
            parsed_to = date.fromisoformat(date_to)
            stmt = stmt.where(Transaction.date <= parsed_to)
            count_stmt = count_stmt.where(Transaction.date <= parsed_to)

        total = (await session.execute(count_stmt)).scalar_one()
        rows = (
            await session.execute(
                stmt.order_by(Transaction.date.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).scalars().all()

    items = [
        TransactionOut(
            id=str(row.id),
            bank_name=row.bank_name,
            card_type=row.card_type,
            date=row.date,
            amount=float(row.amount),
            description=row.description,
            category=row.category,
            upload_id=str(row.upload_id),
        )
        for row in rows
    ]
    return TransactionListResponse(items=items, total=total, page=page, page_size=page_size)


@router.get("/transactions/{transaction_id}", response_model=TransactionOut)
async def get_transaction(transaction_id: str) -> TransactionOut:
    async with AsyncSessionLocal() as session:
        row = await session.get(Transaction, transaction_id)

    if not row:
        raise HTTPException(status_code=404, detail="Transaction not found")

    return TransactionOut(
        id=str(row.id),
        bank_name=row.bank_name,
        card_type=row.card_type,
        date=row.date,
        amount=float(row.amount),
        description=row.description,
        category=row.category,
        upload_id=str(row.upload_id),
    )
