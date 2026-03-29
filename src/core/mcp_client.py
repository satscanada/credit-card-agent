import logging

import httpx

from src.core.config import settings

logger = logging.getLogger(__name__)

_TIMEOUT = 30.0


class MCPClient:
    """Thin async HTTP wrapper for the MCP tool server."""

    def __init__(self, base_url: str | None = None) -> None:
        self._base_url = (base_url or settings.mcp_server_url).rstrip("/")

    async def _post(self, tool_name: str, payload: dict) -> dict | list:
        url = f"{self._base_url}/tools/{tool_name}"
        async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
            response = await client.post(url, json=payload)
            response.raise_for_status()
            return response.json()

    async def query_transactions(
        self,
        date_from: str | None = None,
        date_to: str | None = None,
        bank_name: str | None = None,
        card_type: str | None = None,
        min_amount: float | None = None,
        max_amount: float | None = None,
    ) -> list:
        payload = {
            k: v for k, v in {
                "date_from": date_from,
                "date_to": date_to,
                "bank_name": bank_name,
                "card_type": card_type,
                "min_amount": min_amount,
                "max_amount": max_amount,
            }.items()
            if v is not None
        }
        return await self._post("query_transactions", payload)

    async def get_statistics(
        self,
        period: str = "month",
        bank_name: str | None = None,
    ) -> dict:
        payload: dict = {"period": period}
        if bank_name:
            payload["bank_name"] = bank_name
        return await self._post("get_statistics", payload)

    async def search_similar(self, query_text: str, limit: int = 10) -> list:
        return await self._post("search_similar", {"query_text": query_text, "limit": limit})

    async def detect_subscriptions(self, confidence_threshold: float = 0.7) -> list:
        return await self._post("detect_subscriptions", {"confidence_threshold": confidence_threshold})


# Module-level singleton — import this in agents and API routers
mcp_client = MCPClient()
