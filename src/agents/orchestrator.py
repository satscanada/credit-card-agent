"""Agent orchestrator.

Routes user queries to the appropriate ADK agent based on keyword-based
intent classification:
  - subscription / recurring / membership  →  Subscription Agent
  - everything else                         →  Analysis Agent
"""
import logging

from src.agents.analysis_agent import run_analysis
from src.agents.subscription_agent import run_subscription_analysis

logger = logging.getLogger(__name__)

# Keywords that indicate a subscription / recurring-charge query
_SUBSCRIPTION_KEYWORDS = frozenset(
    {
        "subscription",
        "subscriptions",
        "recurring",
        "membership",
        "memberships",
        "monthly charge",
        "monthly charges",
        "repeat",
        "repeating",
        "automatic",
        "auto-renew",
        "autorenew",
        "billed monthly",
        "billed annually",
    }
)


def _classify(query: str) -> tuple[str, str]:
    """Return (agent_name, routing_reason) for *query*."""
    lower = query.lower()
    matched = [kw for kw in _SUBSCRIPTION_KEYWORDS if kw in lower]
    if matched:
        return (
            "subscription",
            f"Query contains subscription/recurring keyword(s): {', '.join(matched)}",
        )
    return "analysis", "No subscription keywords found — routing to spending analysis"


async def run(query: str) -> tuple[str, str, str]:
    """Route *query* to the correct agent and return (response, agent_name, routing_reason)."""
    agent_name, routing_reason = _classify(query)
    logger.info("Orchestrator: query=%.80s → agent=%s (%s)", query, agent_name, routing_reason)

    if agent_name == "subscription":
        response = await run_subscription_analysis(query)
    else:
        response = await run_analysis(query)

    return response, agent_name, routing_reason
