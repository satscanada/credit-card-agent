"""GET /api/stats — spending summary and subscription detection."""
import logging
from typing import Optional

from fastapi import APIRouter, Query

from src.api.schemas import CardBreakdown, CategoryStat, StatsSummaryResponse, SubscriptionItem, SubscriptionsResponse
from src.core.mcp_client import mcp_client

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/stats/summary", response_model=StatsSummaryResponse)
async def stats_summary(
    period: str = Query(default="month", pattern="^(month|quarter|year)$"),
    bank_name: Optional[str] = Query(default=None),
) -> StatsSummaryResponse:
    """Return aggregated spending statistics for the given period."""
    data = await mcp_client.get_statistics(period=period, bank_name=bank_name)
    categories = [
        CategoryStat(name=c["name"], amount=c["amount"], pct=c["pct"])
        for c in data.get("top_categories", [])
    ]
    breakdown = [
        CardBreakdown(card_type=c["card_type"], amount=float(c["amount"]), count=c["count"])
        for c in data.get("card_breakdown", [])
    ]
    return StatsSummaryResponse(
        total_spend=data.get("total_spend", 0.0),
        avg_monthly=data.get("avg_monthly", 0.0),
        top_categories=categories,
        card_breakdown=breakdown,
    )


@router.get("/stats/subscriptions", response_model=SubscriptionsResponse)
async def stats_subscriptions(
    confidence_threshold: float = Query(default=0.7, ge=0.0, le=1.0),
) -> SubscriptionsResponse:
    """Return detected recurring subscriptions and estimated monthly cost."""
    items = await mcp_client.detect_subscriptions(confidence_threshold=confidence_threshold)
    subscriptions = [
        SubscriptionItem(
            description=s["description"],
            amount=float(s["amount"]),
            frequency_days=float(s["frequency_days"]),
            occurrences=s["occurrences"],
            next_expected_date=s.get("next_expected_date"),
        )
        for s in items
    ]

    # Prorate to monthly cost: amount * (30 / frequency_days)
    monthly_cost = sum(
        s.amount * (30.0 / s.frequency_days) if s.frequency_days > 0 else 0
        for s in subscriptions
    )
    return SubscriptionsResponse(
        subscriptions=subscriptions,
        estimated_monthly_cost=round(monthly_cost, 2),
    )
