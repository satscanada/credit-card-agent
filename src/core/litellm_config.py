import logging

import litellm

from src.core.config import settings

logger = logging.getLogger(__name__)

# Suppress litellm's verbose output
litellm.set_verbose = False

# Route all calls through the LiteLLM proxy
litellm.api_key = settings.litellm_api_key
if settings.litellm_api_base:
    litellm.api_base = settings.litellm_api_base

# Global retry/timeout settings
litellm.num_retries = 2          # 3 attempts total; reduce from default to fail faster
litellm.request_timeout = 30     # 30s per attempt is plenty for a local proxy
litellm.retry_after = 0          # no wait between retries (proxy is local)

LITELLM_MODEL = settings.litellm_model                   # gemini-3-flash-preview
LITELLM_FALLBACK_MODEL = settings.litellm_fallback_model  # claude-haiku-4-5

logger.info("LiteLLM configured: model=%s fallback=%s base=%s", LITELLM_MODEL, LITELLM_FALLBACK_MODEL, settings.litellm_api_base)


def _proxy_model(model: str) -> str:
    """Prefix model with 'openai/' when a proxy is configured.

    LiteLLM SDK hard-routes gemini-* and claude-* to their native providers
    (Vertex AI, Anthropic) regardless of api_base. Prefixing with 'openai/'
    switches it to OpenAI-compatible routing, which hits the proxy URL instead.
    The proxy itself handles the actual provider routing.
    """
    if settings.litellm_api_base and not model.startswith("openai/"):
        return f"openai/{model}"
    return model


def _proxy_kwargs() -> dict:
    """Base kwargs for every completion call when a proxy is configured."""
    kwargs: dict = {"api_key": settings.litellm_api_key}
    if settings.litellm_api_base:
        kwargs["api_base"] = settings.litellm_api_base
    return kwargs


async def complete(messages: list[dict], **kwargs) -> str:
    """Call primary model; fall back to fallback model on any error.

    Retries (3 attempts, exponential backoff) are handled by litellm.num_retries.
    Returns the text content of the first choice.
    """
    proxy = _proxy_kwargs()
    try:
        response = await litellm.acompletion(
            model=_proxy_model(LITELLM_MODEL),
            messages=messages,
            **proxy,
            **kwargs,
        )
        return response.choices[0].message.content
    except Exception as primary_exc:
        logger.warning("Primary model %s failed (%s), trying fallback", LITELLM_MODEL, primary_exc)
        response = await litellm.acompletion(
            model=_proxy_model(LITELLM_FALLBACK_MODEL),
            messages=messages,
            **proxy,
            **kwargs,
        )
        return response.choices[0].message.content
