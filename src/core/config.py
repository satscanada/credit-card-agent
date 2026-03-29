import logging
from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Database
    database_url: str = Field(..., description="PostgreSQL connection string")
    pgvector_dimension: int = Field(default=1024, description="Voyage AI embedding dimensions")

    # Voyage AI
    voyage_ai_api_key: str = Field(..., description="Voyage AI API key")
    voyage_model: str = Field(default="voyage-4", description="Voyage AI embedding model")

    # LiteLLM
    litellm_api_key: str = Field(..., description="LiteLLM API key")
    litellm_api_base: str | None = Field(default=None, description="LiteLLM proxy base URL (omit for local SDK)")
    litellm_model: str = Field(
        default="gemini/gemini-2.5-flash-preview-04-17",
        description="Primary LLM model (provider/model format)",
    )
    litellm_fallback_model: str = Field(
        default="claude/claude-haiku-4-5",
        description="Fallback LLM model (provider/model format)",
    )

    # MCP Server
    mcp_server_url: str = Field(default="http://localhost:7101", description="MCP server base URL")

    # App URLs
    api_url: str = Field(default="http://localhost:7102", description="FastAPI server URL")
    frontend_url: str = Field(default="http://localhost:7103", description="Next.js frontend URL")

    @field_validator("database_url")
    @classmethod
    def validate_database_url(cls, v: str) -> str:
        if not v.startswith("postgresql"):
            raise ValueError("database_url must start with 'postgresql'")
        return v



@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    logger.info("Settings loaded: model=%s fallback=%s", settings.litellm_model, settings.litellm_fallback_model)
    return settings


settings = get_settings()
