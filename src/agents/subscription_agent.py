"""Google ADK Subscription Agent.

Handles recurring charge detection and subscription analysis.
Uses two MCP tools: query_transactions, detect_subscriptions.
"""
import json
import logging
from typing import Optional

from google.adk.agents import LlmAgent
from google.adk.tools import FunctionTool

from src.agents.base_agent import make_litellm_model, run_agent
from src.core.mcp_client import mcp_client

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """You are a subscription and recurring-charge analyst for personal credit card data.
You have access to a database of the user's credit card transactions.

Rules:
- A subscription is any charge that repeats at intervals of 35 days or less with
  amount variance less than 5%.
- Always list the next expected charge date for each subscription you identify.
- Format all currency amounts in CAD (e.g. $15.99 CAD).
- Estimate the total monthly subscription cost by prorating all detected subscriptions
  to a 30-day period.
- Flag subscriptions the user may have forgotten about (infrequent or high-cost).
- Positive amounts are charges; negative amounts are payments or credits.
- Be specific — list the merchant name, amount, frequency, and next expected date.
"""


async def query_transactions(
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    bank_name: Optional[str] = None,
    card_type: Optional[str] = None,
    min_amount: Optional[float] = None,
    max_amount: Optional[float] = None,
) -> str:
    """Query credit card transactions with optional filters.

    Returns a JSON list of matching transactions with fields:
    id, bank_name, card_type, date, amount, description, category.

    Args:
        date_from: Start date filter in YYYY-MM-DD format (optional).
        date_to: End date filter in YYYY-MM-DD format (optional).
        bank_name: Filter by bank name, e.g. 'RBC', 'TD' (optional).
        card_type: Filter by card type: Visa, Mastercard, Amex, Discover (optional).
        min_amount: Minimum transaction amount in CAD (optional).
        max_amount: Maximum transaction amount in CAD (optional).
    """
    result = await mcp_client.query_transactions(
        date_from=date_from,
        date_to=date_to,
        bank_name=bank_name,
        card_type=card_type,
        min_amount=min_amount,
        max_amount=max_amount,
    )
    return json.dumps(result)


async def detect_subscriptions(confidence_threshold: float = 0.7) -> str:
    """Detect recurring subscription charges in the transaction history.

    Uses heuristics: same description + similar amount appearing on consistent
    25-35 day intervals. Returns a JSON list of suspected subscriptions with:
    description, amount, frequency, next_expected_date, confidence.

    Args:
        confidence_threshold: Minimum confidence score to include (0.0-1.0, default 0.7).
    """
    result = await mcp_client.detect_subscriptions(
        confidence_threshold=confidence_threshold
    )
    return json.dumps(result)


def _build_agent() -> LlmAgent:
    tools = [
        FunctionTool(query_transactions),
        FunctionTool(detect_subscriptions),
    ]
    return LlmAgent(
        name="subscription_agent",
        model=make_litellm_model(),
        instruction=_SYSTEM_PROMPT,
        tools=tools,
    )


_agent = _build_agent()


async def run_subscription_analysis(query: str) -> str:
    """Run the subscription agent for *query* and return the response text."""
    logger.info("SubscriptionAgent query: %.120s", query)
    response = await run_agent(_agent, query)
    logger.info("SubscriptionAgent response: %.120s", response)
    return response
