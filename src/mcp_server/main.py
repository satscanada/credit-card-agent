import logging

from fastapi import Depends, FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_db
from src.mcp_server import tools
from src.mcp_server.schemas import (
    DetectSubscriptionsInput,
    GetStatisticsInput,
    QueryFilters,
    SearchSimilarInput,
)

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Credit Card MCP Server",
    description="MCP-style tool server for credit card transaction analysis",
    version="1.0.0",
)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.get("/tools")
async def list_tools() -> dict:
    return {
        "tools": [
            {
                "name": "query_transactions",
                "description": "Filter and retrieve transactions by date, bank, card type, or amount range",
                "input_schema": QueryFilters.model_json_schema(),
            },
            {
                "name": "get_statistics",
                "description": "Aggregate spending statistics for a period with category and card breakdown",
                "input_schema": GetStatisticsInput.model_json_schema(),
            },
            {
                "name": "search_similar",
                "description": "Semantic similarity search over transaction descriptions using pgvector cosine distance",
                "input_schema": SearchSimilarInput.model_json_schema(),
            },
            {
                "name": "detect_subscriptions",
                "description": "Detect recurring charges using 25-35 day interval and <5% amount variance heuristic",
                "input_schema": DetectSubscriptionsInput.model_json_schema(),
            },
        ]
    }


@app.post("/tools/query_transactions")
async def query_transactions_endpoint(
    filters: QueryFilters,
    session: AsyncSession = Depends(get_db),
) -> list:
    return await tools.query_transactions(session, filters)


@app.post("/tools/get_statistics")
async def get_statistics_endpoint(
    inp: GetStatisticsInput,
    session: AsyncSession = Depends(get_db),
) -> dict:
    result = await tools.get_statistics(session, inp)
    return result.model_dump()


@app.post("/tools/search_similar")
async def search_similar_endpoint(
    inp: SearchSimilarInput,
    session: AsyncSession = Depends(get_db),
) -> list:
    return await tools.search_similar(session, inp)


@app.post("/tools/detect_subscriptions")
async def detect_subscriptions_endpoint(
    inp: DetectSubscriptionsInput,
    session: AsyncSession = Depends(get_db),
) -> list:
    return await tools.detect_subscriptions(session, inp)
