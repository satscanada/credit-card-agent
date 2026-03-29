from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field


# --- Tool 1: query_transactions ---

class QueryFilters(BaseModel):
    date_from: date | None = None
    date_to: date | None = None
    bank_name: str | None = None
    card_type: str | None = None
    min_amount: Decimal | None = None
    max_amount: Decimal | None = None


class TransactionOut(BaseModel):
    id: str
    bank_name: str
    card_type: str
    date: date
    amount: Decimal
    description: str
    category: str | None = None


# --- Tool 2: get_statistics ---

class GetStatisticsInput(BaseModel):
    period: str = Field(default="month", description="month | quarter | year")
    bank_name: str | None = None


class CategoryBreakdown(BaseModel):
    name: str
    amount: Decimal
    pct: float


class CardBreakdown(BaseModel):
    card_type: str
    amount: Decimal
    count: int


class StatsOut(BaseModel):
    period: str
    transaction_count: int
    total_spend: Decimal
    avg_monthly: Decimal
    top_categories: list[CategoryBreakdown]
    card_breakdown: list[CardBreakdown]


# --- Tool 3: search_similar ---

class SearchSimilarInput(BaseModel):
    query_text: str
    limit: int = Field(default=10, ge=1, le=100)


class SimilarTransaction(BaseModel):
    id: str
    bank_name: str
    card_type: str
    date: date
    amount: Decimal
    description: str
    similarity: float


# --- Tool 4: detect_subscriptions ---

class DetectSubscriptionsInput(BaseModel):
    confidence_threshold: float = Field(default=0.7, ge=0.0, le=1.0)


class Subscription(BaseModel):
    description: str
    amount: Decimal
    frequency_days: float
    occurrences: int
    next_expected_date: date | None = None
    confidence: float
