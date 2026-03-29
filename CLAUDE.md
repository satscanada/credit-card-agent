# CLAUDE.md — Personal Credit Card Agent

This file provides complete context for Claude Code (or any AI coding assistant) working on this project. Read this before touching any file.

---

## Project Documents

| File | Purpose | When to use |
|---|---|---|
| `CLAUDE.md` | This file — full project context and rules | Claude Code reads this automatically |
| `TODO.md` | Task list — numbered tasks across 11 phases | Check before every coding session; update status as tasks complete |
| `DEVELOPMENT_PLAN.md` | Architecture, stack decisions, directory structure | Reference when creating new files or making design decisions |
| `GUIDE.md` | Learning guide — concepts explained per phase | Read before each phase to understand the "why" |

## Claude Code Workflow

Every coding session should follow this pattern:

1. Open `TODO.md` — find the next `[ ]` pending task
2. Tell Claude Code: _"Check TODO.md. I'm working on task X.X. Implement it following the rules in CLAUDE.md."_
3. After Claude Code generates the file, review and understand it — don't just run it
4. Test the task (each task in TODO.md has a verification step)
5. Mark the task `[x]` in TODO.md before moving to the next

**If you are resuming a session**, say: _"Read CLAUDE.md and TODO.md. Tell me the last completed task and the next pending task."_

---

## Project Purpose

A **personal learning project** to master agent architecture, MCP server development, pgvector knowledge bases, and Google ADK orchestration. The domain is credit card transaction analysis. This is NOT a production system — correctness and learnability matter more than scale.

---

## What This Project Does

1. Accepts CSV uploads of personal credit card transactions
2. Stores transactions in PostgreSQL with Voyage AI vector embeddings (pgvector)
3. Exposes data via an MCP server with 4 typed tools
4. Runs two Google ADK agents:
   - **Analysis Agent**: spending patterns, category breakdown, monthly trends
   - **Subscription Agent**: detects recurring charges (subscriptions, memberships)
5. Routes all LLM calls through LiteLLM for model-agnostic operation
6. Serves a Next.js UI: CSV upload, transaction viewer, chat interface, stats dashboard
7. **Phase 11 — Agent Trace UI**: every chat response shows a visual timeline of the orchestration — which agent was chosen, which tools it called (with inputs/outputs), and how long each step took

---

## Stack and Versions

```
Python:       3.12+
Package mgr:  uv (NOT pip directly)
Web fw:       FastAPI 0.115+
ORM:          SQLAlchemy 2.0+ (async)
Migrations:   Alembic
DB:           PostgreSQL 16 + pgvector extension
Embeddings:   Voyage AI SDK (voyage-3 model, 1024 dims)
LLM router:   LiteLLM 1.40+
Orchestration:Google ADK
Frontend:     Next.js 14 (App Router) + Tailwind CSS 3 + TypeScript
Validation:   Pydantic v2
Linting:      ruff + mypy
```

---

## CSV Format (CRITICAL — validate strictly)

```csv
bank_name,card_type,date,amount,description
RBC,Visa,2024-01-15,45.67,Grocery Store
TD,Mastercard,2024-01-16,-1200.00,Monthly Payment
```

- `bank_name`: string, required
- `card_type`: `Visa` | `Mastercard` | `Amex` | `Discover` (exact values)
- `date`: `YYYY-MM-DD` (ISO 8601)
- `amount`: decimal; positive = charge, negative = payment/credit
- `description`: string, max 255 chars

**Reject the entire file if any row fails validation. Return row number and reason.**

---

## Database Schema

```sql
-- Enable extension first (in migration)
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE transactions (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    bank_name   VARCHAR(100) NOT NULL,
    card_type   VARCHAR(20) NOT NULL,
    date        DATE NOT NULL,
    amount      NUMERIC(10,2) NOT NULL,
    description TEXT NOT NULL,
    embedding   vector(1024),          -- Voyage AI voyage-3 dimensions
    category    VARCHAR(100),          -- AI-inferred category (nullable)
    created_at  TIMESTAMPTZ DEFAULT NOW(),
    upload_id   UUID NOT NULL          -- group rows by upload batch
);

CREATE INDEX ON transactions USING ivfflat (embedding vector_cosine_ops)
    WITH (lists = 100);
CREATE INDEX ON transactions (date);
CREATE INDEX ON transactions (bank_name);
CREATE INDEX ON transactions (upload_id);
```

---

## MCP Server (src/mcp_server/)

Port: `7101`. All tools return JSON. Use FastAPI with `mcp` library conventions.

### Tool 1: `query_transactions`
```python
# Input: filters (date_from, date_to, bank_name, card_type, min_amount, max_amount)
# Output: list of matching transactions (id, bank_name, card_type, date, amount, description, category)
```

### Tool 2: `get_statistics`
```python
# Input: period (month/quarter/year), bank_name (optional)
# Output: total_spend, avg_monthly, top_categories [{name, amount, pct}], card_breakdown
```

### Tool 3: `search_similar`
```python
# Input: query_text (natural language), limit (default 10)
# Output: semantically similar transactions using cosine similarity on embeddings
# Uses Voyage AI to embed query_text first, then pgvector similarity search
```

### Tool 4: `detect_subscriptions`
```python
# Input: confidence_threshold (0.0-1.0, default 0.7)
# Output: list of suspected subscriptions [{description, amount, frequency, next_expected_date, confidence}]
# Heuristic: same description + similar amount appearing on consistent intervals
```

---

## Agents (src/agents/)

### Analysis Agent
- **Model**: `gemini-3-flash-preview` via LiteLLM proxy (proxy routes to actual provider)
- **Tools available**: `query_transactions`, `get_statistics`, `search_similar`
- **Goal**: Answer questions about spending patterns, trends, anomalies
- **System prompt key points**: Always cite the specific transactions that support conclusions. Format currency as CAD. Group spending into these categories: Food & Dining, Transportation, Entertainment, Subscriptions, Shopping, Utilities, Healthcare, Other.

### Subscription Agent
- **Model**: `gemini-3-flash-preview` via LiteLLM proxy
- **Tools available**: `query_transactions`, `detect_subscriptions`
- **Goal**: Identify all recurring charges, estimate monthly subscription cost, flag potential unwanted subscriptions
- **System prompt key points**: A subscription is any charge that repeats at ≤35-day intervals with amount variance < 5%. Always list the next expected charge date.

### Orchestrator (src/agents/orchestrator.py)
- Routes user queries to the appropriate agent based on intent classification
- Intent: "subscription" / "recurring" / "membership" → Subscription Agent
- Intent: everything else → Analysis Agent
- Both agents can be invoked in sequence for complex queries

---

## LiteLLM Configuration

```python
# src/core/litellm_config.py — see actual file for full implementation
#
# Key pattern: LITELLM_MODEL = "gemini-3-flash-preview", LITELLM_FALLBACK_MODEL = "claude-haiku-4-5"
# All calls go through LiteLLM proxy at http://127.0.0.1:4000
#
# CRITICAL — _proxy_model() prefix trick:
#   LiteLLM SDK recognises "gemini-*" and "claude-*" model names and hard-routes them to
#   Vertex AI / Anthropic native auth, IGNORING api_base. Prefix with "openai/" to force
#   OpenAI-compatible routing through the proxy instead.
#
#   def _proxy_model(model: str) -> str:
#       if settings.litellm_api_base and not model.startswith("openai/"):
#           return f"openai/{model}"   # "openai/gemini-3-flash-preview" hits the proxy
#       return model
#
# Always use _proxy_model() when calling litellm.acompletion() — never pass the raw model string.
```

---

## Voyage AI Embeddings

```python
# src/ingestion/embedder.py
import voyageai

client = voyageai.Client()  # reads VOYAGE_AI_API_KEY from env

def embed_transaction(description: str) -> list[float]:
    result = client.embed(
        [description],
        model="voyage-3",
        input_type="document"   # for storage
    )
    return result.embeddings[0]  # 1024 dims

def embed_query(query: str) -> list[float]:
    result = client.embed(
        [query],
        model="voyage-3",
        input_type="query"       # for search
    )
    return result.embeddings[0]
```

**Batch embedding**: use `client.embed(list_of_texts, ...)` — max 128 per call. Always batch on CSV upload.

---

## Code Style Rules

- Use `async/await` throughout FastAPI and SQLAlchemy (async engine)
- Pydantic v2 models for all inputs/outputs (use `model_validator`, not `validator`)
- Never use `print()` — use `logging.getLogger(__name__)`
- Never hardcode API keys — always read from `os.getenv()` or `settings`
- Type-annotate all function signatures
- Max function length: 50 lines. Split longer functions.
- Error handling: always return structured error responses `{"error": "...", "detail": "..."}`

---

## Frontend Conventions (Next.js)

- App Router only (no Pages Router)
- All API calls go through `src/lib/api.ts` (never fetch directly in components)
- Use `shadcn/ui` components where possible
- Tailwind only — no inline styles, no CSS modules
- Types: always define TypeScript interfaces for API responses in `src/types/`

---

## Running the Project

```bash
# Start database
docker-compose up -d

# Install Python deps
uv sync

# Run migrations
uv run alembic upgrade head

# Start MCP server
uv run uvicorn src.mcp_server.main:app --port 7101 --reload

# Start API server
uv run uvicorn src.api.main:app --port 7102 --reload

# Start frontend
cd frontend && npm run dev  # runs on port 7103
```

---

## Common Pitfalls to Avoid

1. **pgvector index**: Create AFTER bulk insert, not before — building the IVFFlat index on an empty table is useless
2. **Voyage AI rate limits**: Max 300 RPM on free tier — always batch embed, never embed one-by-one in a loop
3. **LiteLLM proxy routing**: Model strings like `gemini-*` get hard-routed to Vertex AI by the SDK regardless of `api_base`. Always use `_proxy_model()` which prefixes with `openai/` to force proxy routing. See `src/core/litellm_config.py`.
4. **Google ADK async**: ADK's `Runner` is async — never call it with `asyncio.run()` inside an already-running event loop (use `await` instead)
5. **CSV date parsing**: Use `datetime.strptime(date_str, "%Y-%m-%d")` — pandas auto-parsing can silently reformat dates
6. **pgvector cosine search**: Use `<=>` operator for cosine distance, `<->` for L2 — always use `<=>` with Voyage embeddings
7. **Negative amounts**: Payments show as negative — always filter `amount > 0` for spending analysis unless specifically asked
8. **LLM call latency**: 5+ second response time is normal for LLM inference through the proxy. Streaming (Phase 8) mitigates perceived latency in the chat UI.

---

## Test Data

Sample CSV for testing is at `tests/fixtures/sample_transactions.csv` — contains 100 rows across 4 banks, 4 card types, 6 months of data, with 3 intentionally planted subscriptions (Netflix $15.99 monthly, Spotify $9.99 monthly, Gym $49.00 monthly).
