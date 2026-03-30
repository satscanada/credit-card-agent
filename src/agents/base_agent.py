"""Shared ADK agent infrastructure.

Provides:
- `make_litellm_model()` — builds a LiteLlm instance using LiteLLM proxy config
- `run_agent()` — runs an LlmAgent for a single query and returns the final text
"""
import logging
import uuid

from google.adk.agents import LlmAgent
from google.adk.models.lite_llm import LiteLlm
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types

from src.core.config import settings
from src.core.litellm_config import LITELLM_MODEL, _proxy_kwargs, _proxy_model

logger = logging.getLogger(__name__)

_APP_NAME = "credit-card-agent"


def make_litellm_model() -> LiteLlm:
    """Return a LiteLlm model instance routed through the LiteLLM proxy."""
    kwargs = _proxy_kwargs()
    return LiteLlm(
        model=_proxy_model(LITELLM_MODEL),
        api_base=kwargs.get("api_base"),
        api_key=kwargs.get("api_key"),
        drop_params=True,  # silently drop unsupported params (e.g. stream_options)
    )


async def run_agent(agent: LlmAgent, query: str) -> str:
    """Run *agent* for a single *query* and return the final text response.

    Creates a fresh in-memory session per call so agents are stateless across
    requests (correct behaviour for a REST API backend).
    """
    session_service = InMemorySessionService()
    runner = Runner(
        app_name=_APP_NAME,
        agent=agent,
        session_service=session_service,
    )

    user_id = "api-user"
    session_id = str(uuid.uuid4())
    await session_service.create_session(
        app_name=_APP_NAME,
        user_id=user_id,
        session_id=session_id,
    )

    message = types.Content(
        role="user",
        parts=[types.Part(text=query)],
    )

    final_text = ""
    async for event in runner.run_async(
        user_id=user_id,
        session_id=session_id,
        new_message=message,
    ):
        if event.is_final_response() and event.content and event.content.parts:
            for part in event.content.parts:
                if part.text:
                    final_text += part.text

    if not final_text:
        logger.warning("Agent %s returned no text for query: %.80s", agent.name, query)
        final_text = "(no response)"

    return final_text.strip()
