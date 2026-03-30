"""Google ADK Analysis Agent.

Handles spending pattern analysis, category breakdowns, and transaction search.
Uses three MCP tools: query_transactions, get_statistics, search_similar.
"""
import json
import logging
from typing import Optional

from google.adk.agents import LlmAgent
from google.adk.tools import FunctionTool

from src.agents.base_agent import make_litellm_model, run_agent
from src.core.mcp_client import mcp_client

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """You are a personal finance analyst specializing in credit card spending analysis.
You have access to a database of the user's credit card transactions.

Rules:
- Always cite the specific transactions or data that support your conclusions.
- Format all currency amounts in CAD (e.g. $45.67 CAD).
- Group spending into exactly these 8 categories: Food & Dining, Transportation,
  Entertainment, Subscriptions, Shopping, Utilities, Healthcare, Other.
- Be concise and specific — avoid generic financial advice.
- When asked about trends or patterns, compare across time periods where possible.
- Positive amounts are charges; negative amounts are payments or credits.
- Always filter to amount > 0 for spending analysis unless the user asks about payments.
"""

_TOOLS: list[FunctionTool] = []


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


async def get_statistics(
    period: str = "month",
    bank_name: Optional[str] = None,
) -> str:
    """Get spending statistics for a given time period.

    Returns a JSON object with: total_spend, avg_monthly, top_categories
    (list of {name, amount, pct}), card_breakdown.

    Args:
        period: Time period to summarise — 'month', 'quarter', or 'year'.
        bank_name: Restrict statistics to one bank (optional).
    """
    result = await mcp_client.get_statistics(period=period, bank_name=bank_name)
    return json.dumps(result)


async def search_similar(query_text: str, limit: int = 10) -> str:
    """Search for transactions semantically similar to the query text.

    Uses vector similarity (cosine) on Voyage AI embeddings to find
    transactions whose description is conceptually similar to the query.
    Useful for finding transactions by merchant type, category, or description
    without knowing exact names.

    Args:
        query_text: Natural language description to search for (e.g. 'coffee shop').
        limit: Maximum number of results to return (default 10, max 50).
    """
    result = await mcp_client.search_similar(query_text=query_text, limit=limit)
    return json.dumps(result)


def _build_agent() -> LlmAgent:
    tools = [
        FunctionTool(query_transactions),
        FunctionTool(get_statistics),
        FunctionTool(search_similar),
    ]
    return LlmAgent(
        name="analysis_agent",
        model=make_litellm_model(),
        instruction=_SYSTEM_PROMPT,
        tools=tools,
    )


# Module-level agent instance (created once, reused across requests)
_agent = _build_agent()


async def run_analysis(query: str) -> str:
    """Run the analysis agent for *query* and return the response text."""
    logger.info("AnalysisAgent query: %.120s", query)
    response = await run_agent(_agent, query)
    logger.info("AnalysisAgent response: %.120s", response)
    return response
