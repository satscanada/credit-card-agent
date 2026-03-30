import logging
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal
from statistics import median

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.models import Transaction
from src.ingestion.embedder import embed_query
from src.mcp_server.schemas import (
    CardBreakdown,
    CategoryBreakdown,
    DetectSubscriptionsInput,
    GetStatisticsInput,
    QueryFilters,
    SearchSimilarInput,
    SimilarTransaction,
    StatsOut,
    Subscription,
    TransactionOut,
)

logger = logging.getLogger(__name__)

# Keyword-based categorization (used until LLM categorization is added in S1)
_CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "Food & Dining": [
        "restaurant", "food", "pizza", "burger", "coffee", "tim horton",
        "mcdonald", "subway", "sushi", "grocery", "supermarket", "loblaws",
        "sobeys", "metro", "safeway", "whole foods", "starbucks", "doordash",
        "uber eats", "skip", "freshco", "no frills", "farm boy",
    ],
    "Transportation": [
        "uber", "lyft", "taxi", "transit", "parking", "impark", "presto",
        "gas", "shell", "esso", "petro", "air canada", "westjet", "air can",
        "flight", "train", "via rail", "go transit",
    ],
    "Entertainment": [
        "netflix", "spotify", "apple", "google play", "amazon prime",
        "disney", "hbo", "cinema", "theatre", "concert", "steam", "playstation",
    ],
    "Subscriptions": [
        "subscription", "membership", "monthly", "annual", "recurring",
    ],
    "Shopping": [
        "amazon", "walmart", "costco", "canadian tire", "home depot",
        "ikea", "best buy", "shoppers", "chapters", "indigo", "sport chek",
    ],
    "Utilities": [
        "hydro", "bell", "rogers", "telus", "shaw", "internet", "phone",
        "electric", "water", "enbridge", "utility",
    ],
    "Healthcare": [
        "pharmacy", "shoppers drug", "rexall", "dental", "doctor", "medical",
        "clinic", "hospital", "optometry", "physio",
    ],
}


def _categorize(description: str) -> str:
    desc_lower = description.lower()
    for category, keywords in _CATEGORY_KEYWORDS.items():
        if any(kw in desc_lower for kw in keywords):
            return category
    return "Other"


async def query_transactions(
    session: AsyncSession,
    filters: QueryFilters,
) -> list[TransactionOut]:
    """Return transactions matching the given filters."""
    stmt = select(Transaction)

    if filters.date_from:
        stmt = stmt.where(Transaction.date >= filters.date_from)
    if filters.date_to:
        stmt = stmt.where(Transaction.date <= filters.date_to)
    if filters.bank_name:
        stmt = stmt.where(Transaction.bank_name == filters.bank_name)
    if filters.card_type:
        stmt = stmt.where(Transaction.card_type == filters.card_type)
    if filters.min_amount is not None:
        stmt = stmt.where(Transaction.amount >= filters.min_amount)
    if filters.max_amount is not None:
        stmt = stmt.where(Transaction.amount <= filters.max_amount)

    stmt = stmt.order_by(Transaction.date.desc())
    result = await session.execute(stmt)
    rows = result.scalars().all()

    logger.info("query_transactions: %d results", len(rows))
    return [
        TransactionOut(
            id=str(row.id),
            bank_name=row.bank_name,
            card_type=row.card_type,
            date=row.date,
            amount=row.amount,
            description=row.description,
            category=row.category or _categorize(row.description),
        )
        for row in rows
    ]


async def get_statistics(
    session: AsyncSession,
    inp: GetStatisticsInput,
) -> StatsOut:
    """Aggregate spending stats for the given period."""
    # Use max date in DB as reference so historical data works correctly
    max_date_result = await session.execute(select(func.max(Transaction.date)))
    max_date: date = max_date_result.scalar() or date.today()

    period_days = {"month": 30, "quarter": 90, "year": 365}.get(inp.period, 30)
    months_in_period = {"month": 1, "quarter": 3, "year": 12}.get(inp.period, 1)
    date_from = max_date - timedelta(days=period_days)

    stmt = select(Transaction).where(
        Transaction.date >= date_from,
        Transaction.date <= max_date,
        Transaction.amount > 0,
    )
    if inp.bank_name:
        stmt = stmt.where(Transaction.bank_name == inp.bank_name)

    result = await session.execute(stmt)
    rows = result.scalars().all()

    if not rows:
        return StatsOut(
            period=inp.period,
            transaction_count=0,
            total_spend=Decimal("0"),
            avg_monthly=Decimal("0"),
            top_categories=[],
            card_breakdown=[],
        )

    total_spend = sum(float(r.amount) for r in rows)
    avg_monthly = total_spend / months_in_period

    # Category breakdown
    cat_totals: dict[str, float] = defaultdict(float)
    for r in rows:
        cat = r.category or _categorize(r.description)
        cat_totals[cat] += float(r.amount)

    top_categories = [
        CategoryBreakdown(
            name=cat,
            amount=Decimal(str(round(amt, 2))),
            pct=round(amt / total_spend * 100, 1),
        )
        for cat, amt in sorted(cat_totals.items(), key=lambda x: x[1], reverse=True)
    ]

    # Card breakdown
    card_totals: dict[str, list] = defaultdict(lambda: [0.0, 0])
    for r in rows:
        card_totals[r.card_type][0] += float(r.amount)
        card_totals[r.card_type][1] += 1

    card_breakdown = [
        CardBreakdown(
            card_type=ct,
            amount=Decimal(str(round(vals[0], 2))),
            count=vals[1],
        )
        for ct, vals in sorted(card_totals.items(), key=lambda x: x[1][0], reverse=True)
    ]

    logger.info("get_statistics: period=%s total_spend=%.2f count=%d", inp.period, total_spend, len(rows))
    return StatsOut(
        period=inp.period,
        transaction_count=len(rows),
        total_spend=Decimal(str(round(total_spend, 2))),
        avg_monthly=Decimal(str(round(avg_monthly, 2))),
        top_categories=top_categories,
        card_breakdown=card_breakdown,
    )


async def search_similar(
    session: AsyncSession,
    inp: SearchSimilarInput,
) -> list[SimilarTransaction]:
    """Semantic similarity search using pgvector cosine distance."""
    embedding = embed_query(inp.query_text)
    embedding_str = "[" + ",".join(str(x) for x in embedding) + "]"

    # asyncpg prepared statements can't handle ':param::vector' — the '::' cast
    # conflicts with the ':' bind-parameter prefix.  Inline the vector literal
    # directly; the value is safe (only floats and brackets from embed_query).
    stmt = text(f"""
        SELECT id, bank_name, card_type, date, amount, description,
               1 - (embedding <=> '{embedding_str}'::vector) AS similarity
        FROM transactions
        WHERE embedding IS NOT NULL
        ORDER BY embedding <=> '{embedding_str}'::vector
        LIMIT :limit
    """)

    result = await session.execute(stmt, {"limit": inp.limit})
    rows = result.fetchall()

    logger.info("search_similar: query=%r returned %d results", inp.query_text, len(rows))
    return [
        SimilarTransaction(
            id=str(row.id),
            bank_name=row.bank_name,
            card_type=row.card_type,
            date=row.date,
            amount=row.amount,
            description=row.description,
            similarity=round(float(row.similarity), 4),
        )
        for row in rows
    ]


async def detect_subscriptions(
    session: AsyncSession,
    inp: DetectSubscriptionsInput,
) -> list[Subscription]:
    """Detect recurring charges: 25-35 day interval + <5% amount variance."""
    # Only consider positive charges
    stmt = select(Transaction).where(Transaction.amount > 0).order_by(Transaction.date)
    result = await session.execute(stmt)
    all_txs = result.scalars().all()

    # Group by normalised description
    groups: dict[str, list[Transaction]] = defaultdict(list)
    for tx in all_txs:
        key = tx.description.lower().strip()
        groups[key].append(tx)

    subscriptions: list[Subscription] = []

    for _key, txs in groups.items():
        if len(txs) < 2:
            continue

        txs_sorted = sorted(txs, key=lambda t: t.date)
        dates = [t.date for t in txs_sorted]
        amounts = [float(t.amount) for t in txs_sorted]

        intervals = [(dates[i + 1] - dates[i]).days for i in range(len(dates) - 1)]
        med_interval = median(intervals)

        # Must be in monthly range
        if not (25 <= med_interval <= 35):
            continue

        # Amount variance must be < 5%
        avg_amount = sum(amounts) / len(amounts)
        if avg_amount == 0:
            continue
        amount_variance_pct = (max(amounts) - min(amounts)) / avg_amount
        if amount_variance_pct >= 0.05:
            continue

        # Confidence: weighted by interval closeness to 30d and occurrence count
        interval_score = 1.0 - abs(med_interval - 30.0) / 5.0
        occurrence_score = min(1.0, len(txs) / 6.0)
        confidence = round(interval_score * 0.6 + occurrence_score * 0.4, 3)

        if confidence < inp.confidence_threshold:
            continue

        next_expected = dates[-1] + timedelta(days=int(med_interval))

        subscriptions.append(
            Subscription(
                description=txs_sorted[0].description,
                amount=Decimal(str(round(avg_amount, 2))),
                frequency_days=round(float(med_interval), 1),
                occurrences=len(txs),
                next_expected_date=next_expected,
                confidence=confidence,
            )
        )

    subscriptions.sort(key=lambda s: s.confidence, reverse=True)
    logger.info("detect_subscriptions: found %d subscriptions", len(subscriptions))
    return subscriptions
