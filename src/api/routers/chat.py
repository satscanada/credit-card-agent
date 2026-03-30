"""POST /api/chat — route user message through the orchestrator."""
import logging
import time

from fastapi import APIRouter

from src.agents import orchestrator
from src.api.schemas import ChatRequest, ChatResponse

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest) -> ChatResponse:
    """Send a message to the agent orchestrator and return the response."""
    t0 = time.monotonic()
    response, agent_name, routing_reason = await orchestrator.run(req.message)
    elapsed_ms = int((time.monotonic() - t0) * 1000)

    logger.info(
        "chat: agent=%s elapsed=%dms query=%.80s",
        agent_name,
        elapsed_ms,
        req.message,
    )
    return ChatResponse(response=response, agent=agent_name)
