"""Pydantic models for the FastAPI REST layer."""
from datetime import date
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Upload
# ---------------------------------------------------------------------------

class UploadResponse(BaseModel):
    upload_id: str
    row_count: int
    errors: list[dict]


# ---------------------------------------------------------------------------
# Transactions
# ---------------------------------------------------------------------------

class TransactionOut(BaseModel):
    id: str
    bank_name: str
    card_type: str
    date: date
    amount: float
    description: str
    category: Optional[str] = None
    upload_id: str

    model_config = {"from_attributes": True}


class TransactionListResponse(BaseModel):
    items: list[TransactionOut]
    total: int
    page: int
    page_size: int


# ---------------------------------------------------------------------------
# Chat  (Phase 8 — no trace yet; trace added in Phase 11)
# ---------------------------------------------------------------------------

class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)


class TraceStep(BaseModel):
    step: int
    type: Literal["orchestrator", "tool_call", "tool_result", "llm_call", "llm_response"]
    label: str
    input: Optional[dict | str] = None
    output: Optional[dict | str] = None
    duration_ms: Optional[int] = None


class AgentTrace(BaseModel):
    agent_selected: str
    routing_reason: str
    steps: list[TraceStep]
    total_duration_ms: int


class ChatResponse(BaseModel):
    response: str
    agent: str
    trace: Optional[AgentTrace] = None


# ---------------------------------------------------------------------------
# Stats
# ---------------------------------------------------------------------------

class CategoryStat(BaseModel):
    name: str
    amount: float
    pct: float


class CardBreakdown(BaseModel):
    card_type: str
    amount: float
    count: int


class StatsSummaryResponse(BaseModel):
    total_spend: float
    avg_monthly: float
    top_categories: list[CategoryStat]
    card_breakdown: list[CardBreakdown]


class SubscriptionItem(BaseModel):
    description: str
    amount: float
    frequency_days: float
    occurrences: int
    next_expected_date: Optional[str] = None


class SubscriptionsResponse(BaseModel):
    subscriptions: list[SubscriptionItem]
    estimated_monthly_cost: float
