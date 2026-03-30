# TODO.md — Personal Credit Card Agent

Track every task here. Update status as you build. Use this with Claude Code by saying: "Check TODO.md and implement the next pending task."

**Status legend:** `[ ]` pending · `[~]` in progress · `[x]` done · `[!]` blocked

---

## DAY 1 — Foundation

### Phase 1: Environment Setup (30 min)

- [x] **1.1** Install `uv` — `curl -LsSf https://astral.sh/uv/install.sh | sh`
- [x] **1.2** Create project — `uv init credit-card-agent && cd credit-card-agent`
- [x] **1.3** Add dependencies to `pyproject.toml`
  ```toml
  dependencies = [
    "fastapi>=0.115",
    "uvicorn[standard]",
    "sqlalchemy[asyncio]>=2.0",
    "alembic",
    "asyncpg",
    "psycopg2-binary",
    "pydantic>=2.0",
    "pydantic-settings",
    "voyageai",
    "litellm>=1.40",
    "google-adk",
    "python-multipart",
    "pandas",
    "python-dotenv",
    "ruff",
    "mypy",
  ]
  ```
- [x] **1.4** Run `uv sync`
- [x] **1.5** Create `docker-compose.yml` with PostgreSQL 16 + pgvector
  ```yaml
  services:
    db:
      image: pgvector/pgvector:pg16
      environment:
        POSTGRES_DB: creditcard_agent
        POSTGRES_USER: postgres
        POSTGRES_PASSWORD: password
      ports:
        - "6432:5432"
      volumes:
        - pgdata:/var/lib/postgresql/data
  volumes:
    pgdata:
  ```
- [x] **1.6** Start DB — `docker-compose up -d`
- [x] **1.6a** Create `.env.example` in the project root with all required variables (commit this file — it documents what keys the project needs, but never contains real values):
  ```env
  # Database
  DATABASE_URL=postgresql://postgres:password@localhost:6432/creditcard_agent
  PGVECTOR_DIMENSION=1024

  # Voyage AI — get free key at https://dash.voyageai.com
  VOYAGE_AI_API_KEY=your_voyage_ai_key_here

  # LiteLLM — single gateway for all model access (Gemini primary + Claude Haiku fallback)
  # No individual provider keys needed — LiteLLM handles auth internally
  LITELLM_API_KEY=your_litellm_api_key_here
  LITELLM_API_BASE=https://your-litellm-proxy-url   # omit if using LiteLLM SDK directly (local dev)

  # LiteLLM model config
  LITELLM_MODEL=gemini/gemini-2.5-flash-preview-04-17
  LITELLM_FALLBACK_MODEL=claude/claude-haiku-4-5

  # MCP Server
  MCP_SERVER_URL=http://localhost:8001

  # App URLs
  API_URL=http://localhost:8000
  FRONTEND_URL=http://localhost:3000
  ```
- [x] **1.6b** Add `.env` to `.gitignore` (never commit real keys) — confirm `.env.example` is NOT in `.gitignore`
- [x] **1.7** Copy `.env.example` to `.env` and fill in your real API keys
- [x] **1.8** Create `src/core/config.py` with `pydantic-settings` `Settings` class
- [x] **1.9** Verify DB connection — `uv run python -c "from src.core.database import engine; print('OK')"`

### Phase 2: Database Schema + pgvector (30 min)

- [x] **2.1** Create `src/core/database.py` — async SQLAlchemy engine
- [x] **2.2** Create `src/core/models.py` — `Transaction` ORM model with `vector(1024)` column
- [x] **2.3** Initialise Alembic — `uv run alembic init alembic`
- [x] **2.4** Configure `alembic/env.py` to use async engine and import models
- [x] **2.5** Generate initial migration — `uv run alembic revision --autogenerate -m "initial_schema"`
- [x] **2.6** Add `CREATE EXTENSION IF NOT EXISTS vector;` at top of migration `upgrade()` function
- [x] **2.7** Add IVFFlat index on `embedding` column in migration
- [x] **2.8** Apply migration — `uv run alembic upgrade head`
- [x] **2.9** Verify schema — `psql -h localhost -U postgres -d creditcard_agent -c "\d transactions"`

### Phase 3: CSV Ingestion + Voyage AI Embeddings (45 min)

- [x] **3.0a** Verify `VOYAGE_AI_API_KEY` is set in `.env` — get a free key at `https://dash.voyageai.com`
- [x] **3.0b** Install and smoke-test the Voyage AI SDK:
  ```bash
  uv run python -c "
  import voyageai, os
  client = voyageai.Client(api_key=os.getenv('VOYAGE_AI_API_KEY'))
  result = client.embed(['test transaction'], model='voyage-4', input_type='document')
  print(f'OK — embedding dims: {len(result.embeddings[0])}')
  # Expected output: OK — embedding dims: 1024
  "
  ```
- [x] **3.0c** Confirm output says `embedding dims: 1024` — if different, update `vector(1024)` in the migration before proceeding
- [x] **3.0d** Test asymmetric embedding — document vs query input_type should produce different vectors for the same text (this is expected and correct):
  ```bash
  uv run python -c "
  import voyageai, os
  client = voyageai.Client(api_key=os.getenv('VOYAGE_AI_API_KEY'))
  doc = client.embed(['Netflix subscription'], model='voyage-4', input_type='document').embeddings[0]
  qry = client.embed(['Netflix subscription'], model='voyage-4', input_type='query').embeddings[0]
  print(f'Vectors differ (expected True): {doc[:3] != qry[:3]}')
  "
  ```

- [x] **3.1** Create `src/ingestion/csv_parser.py`
  - Validate CSV headers match required schema
  - Validate each row — return `{"row": N, "error": "..."}` for failures
  - Return list of `TransactionCreate` Pydantic models
- [x] **3.2** Create `src/ingestion/embedder.py`
  - `embed_transaction(description: str) -> list[float]`
  - `embed_query(query: str) -> list[float]`
  - `batch_embed(descriptions: list[str]) -> list[list[float]]` (batches of 128)
- [x] **3.3** Create `src/ingestion/ingestor.py`
  - Accept validated rows + embeddings
  - Generate `upload_id` UUID for the batch
  - Bulk insert using `session.execute(insert(Transaction).values(...))`
- [x] **3.4** Create test fixture `tests/fixtures/sample_transactions.csv` (symlink → `card_transactions.csv`, 860 rows)
- [x] **3.5** Test ingestion — `uv run python -m src.ingestion.ingestor tests/fixtures/sample_transactions.csv`
- [x] **3.6** Verify embeddings stored — `SELECT id, description, vector_dims(embedding) FROM transactions LIMIT 5;`

### Phase 4: MCP Server — 4 Tools (45 min)

- [x] **4.1** Create `src/mcp_server/schemas.py` — Pydantic models for all tool inputs/outputs
- [x] **4.2** Create `src/mcp_server/tools.py` — implement all 4 tool functions
  - `query_transactions(filters: QueryFilters) -> list[TransactionOut]`
  - `get_statistics(period: str, bank_name: str | None) -> StatsOut`
  - `search_similar(query_text: str, limit: int = 10) -> list[SimilarTransaction]`
  - `detect_subscriptions(confidence_threshold: float = 0.7) -> list[Subscription]`
- [x] **4.3** Create `src/mcp_server/main.py` — FastAPI app on port 7101
  - Register each tool as a POST endpoint at `/tools/{tool_name}`
  - Add `/tools` GET endpoint that lists all available tools with schemas
  - Add `/health` endpoint
- [x] **4.4** Implement `detect_subscriptions` heuristic:
  - Group by `lower(description)`
  - Count occurrences per group
  - Calculate median interval between dates
  - Flag as subscription if interval 25–35 days and amount variance < 5%
- [x] **4.5** Start MCP server — `uv run uvicorn src.mcp_server.main:app --port 7101 --reload`
- [x] **4.6** Test all tools via curl or HTTPie
  - `curl http://localhost:7101/tools`
  - `curl -X POST http://localhost:7101/tools/get_statistics -H "Content-Type: application/json" -d '{"period": "month"}'`

### Phase 5: LiteLLM Configuration (30 min)

- [x] **5.1** Create `src/core/litellm_config.py`
  - Configure primary model: `gemini-3-flash-preview` via proxy `http://127.0.0.1:4000/v1`
  - Configure fallback model: `claude-haiku-4-5`
  - Add retry logic (3 attempts, exponential backoff)
- [x] **5.2** Create `src/core/mcp_client.py` — thin wrapper to call MCP server tools via HTTP
- [x] **5.3** Test LiteLLM call — `uv run python -c "import asyncio; from src.core.litellm_config import complete; print(asyncio.run(complete([{'role':'user','content':'hello'}])))"`
- [x] **5.4** Test fallback model — `uv run python -c "import asyncio, litellm; from src.core.litellm_config import _proxy_model, _proxy_kwargs; r = asyncio.run(litellm.acompletion(model=_proxy_model('claude-haiku-4-5'), messages=[{'role':'user','content':'hello'}], **_proxy_kwargs())); print(r.choices[0].message.content)"`

---

## DAY 2 — Agents + UI

### Phase 6: Google ADK — Analysis Agent (45 min)

- [x] **6.1** Read Google ADK quickstart — `https://google.github.io/adk-docs/`
- [x] **6.2** Create `src/agents/base_agent.py` — shared ADK agent setup, MCP tool adapter
- [x] **6.3** Create `src/agents/analysis_agent.py`
  - System prompt: spending analysis role, currency in CAD, 8 categories
  - Tools: `query_transactions`, `get_statistics`, `search_similar` (via MCP client)
  - Export: `async def run_analysis(query: str) -> str`
- [x] **6.4** Test analysis agent:
  ```python
  result = await run_analysis("What are my top 3 spending categories this month?")
  print(result)
  ```
- [x] **6.5** Test analysis agent:
  ```python
  result = await run_analysis("Show me all my dining expenses over $50")
  print(result)
  ```

### Phase 7: Google ADK — Subscription Agent (45 min)

- [x] **7.1** Create `src/agents/subscription_agent.py`
  - System prompt: subscription detection role, 35-day window, 5% variance rule
  - Tools: `query_transactions`, `detect_subscriptions` (via MCP client)
  - Export: `async def run_subscription_analysis(query: str) -> str`
- [x] **7.2** Test subscription agent:
  ```python
  result = await run_subscription_analysis("What subscriptions am I paying for?")
  print(result)
  ```
- [x] **7.3** Create `src/agents/orchestrator.py`
  - Intent classifier: keyword-based (subscription/recurring/membership → Subscription Agent)
  - Route to appropriate agent
  - Export: `async def run(query: str) -> str`
- [x] **7.4** Test orchestrator routes subscription query to Subscription Agent
- [x] **7.5** Test orchestrator routes spending query to Analysis Agent

### Phase 8: FastAPI REST Layer (30 min)

- [x] **8.1** Create `src/api/schemas.py` — request/response Pydantic models
- [x] **8.2** Create `src/api/routers/upload.py`
  - `POST /api/upload` — accept `multipart/form-data` CSV
  - Validate, embed, ingest, return `{upload_id, row_count, errors}`
- [x] **8.3** Create `src/api/routers/transactions.py`
  - `GET /api/transactions` — list with pagination + filters
  - `GET /api/transactions/{id}` — single transaction
- [x] **8.4** Create `src/api/routers/chat.py`
  - `POST /api/chat` — `{message: str}` → `{response: str, agent: str}`
  - Calls orchestrator
- [x] **8.5** Create `src/api/routers/stats.py`
  - `GET /api/stats/summary` — calls `get_statistics` MCP tool
  - `GET /api/stats/subscriptions` — calls `detect_subscriptions` MCP tool
- [x] **8.6** Create `src/api/main.py` — mount all routers, add CORS for localhost:3000
- [x] **8.7** Start API — `uv run uvicorn src.api.main:app --port 7102 --reload`
- [x] **8.8** Test all endpoints with HTTPie or Postman

### Phase 9: Next.js Frontend (45 min)

- [ ] **9.1** Scaffold frontend — `npx create-next-app@latest frontend --typescript --tailwind --app`
- [ ] **9.2** Add shadcn/ui — `npx shadcn-ui@latest init`
- [ ] **9.3** Create `src/lib/api.ts` — typed API client for all backend endpoints
- [ ] **9.4** Create `src/types/index.ts` — TypeScript interfaces for Transaction, Stats, ChatMessage
- [ ] **9.5** Build `UploadDropzone` component
  - Drag-and-drop or click to upload CSV
  - Show validation errors per row
  - Show success: row count + upload ID
- [ ] **9.6** Build `TransactionTable` component
  - Columns: Date, Bank, Card Type, Amount (colour coded +/-), Description, Category
  - Sortable by date and amount
  - Pagination (20 rows per page)
  - Filter by bank and date range
- [ ] **9.7** Build `StatsDashboard` component
  - Total spend card
  - Category breakdown (bar chart using native SVG or recharts)
  - Subscription summary card
- [ ] **9.8** Build `ChatWindow` component
  - Message input + send button
  - Conversation history display
  - Show which agent responded (badge)
  - Loading skeleton while waiting
- [ ] **9.9** Wire up pages in `app/` directory
  - `/` → Dashboard with stats
  - `/upload` → UploadDropzone
  - `/transactions` → TransactionTable
  - `/chat` → ChatWindow
- [ ] **9.10** Add navigation sidebar

### Phase 10: Integration Testing (15 min)

- [ ] **10.1** Upload `tests/fixtures/sample_transactions.csv` via UI
- [ ] **10.2** Verify all 50+ rows appear in transaction viewer
- [ ] **10.3** Chat: "What is my biggest expense category?" — verify Analysis Agent responds
- [ ] **10.4** Chat: "What subscriptions am I paying?" — verify Subscription Agent detects Netflix, Spotify, Gym
- [ ] **10.5** Chat: "Show me all grocery purchases over $30"
- [ ] **10.6** Stats dashboard shows correct totals
- [ ] **10.7** Swap `LITELLM_MODEL` to `claude/claude-haiku-4-5` in `.env`, restart API, rerun chat tests — verify same results with fallback model

### Phase 11: Agent Orchestration Trace UI (45 min)

Goal: make the agent pipeline visible — every chat response should show exactly what happened under the hood: which agent was chosen, which tools it called, what they returned, and how long each step took.

#### 11a — Backend: Structured Trace Emission

- [ ] **11.1** Add `TraceStep` and `AgentTrace` Pydantic models to `src/api/schemas.py`
  ```python
  class TraceStep(BaseModel):
      step: int
      type: Literal["orchestrator", "tool_call", "tool_result", "llm_call", "llm_response"]
      label: str               # human-readable: "Routing query", "Calling search_similar", …
      input: dict | str | None = None
      output: dict | str | None = None
      duration_ms: int | None = None

  class AgentTrace(BaseModel):
      agent_selected: str      # "analysis" | "subscription"
      routing_reason: str      # why the orchestrator chose this agent
      steps: list[TraceStep]
      total_duration_ms: int
  ```
- [ ] **11.2** Instrument `src/agents/orchestrator.py` to build and return an `AgentTrace` alongside the response string
  - Record step 0: orchestrator intent classification (input = user query, output = agent name + reason)
  - Each MCP tool call records: step N input (the args sent), step N+1 output (the JSON returned), duration
  - Final step: LLM synthesis (input = condensed prompt, output = first 200 chars of response, duration)
- [ ] **11.3** Instrument `src/agents/analysis_agent.py` and `src/agents/subscription_agent.py` to accept a `trace: AgentTrace` parameter and append tool-call steps as they execute
- [ ] **11.4** Update `POST /api/chat` response schema to include `trace: AgentTrace`
  ```json
  {
    "response": "Your top category is...",
    "agent": "analysis",
    "trace": {
      "agent_selected": "analysis",
      "routing_reason": "Query contains spending/category keywords",
      "steps": [
        {"step": 0, "type": "orchestrator", "label": "Routing query", "output": "analysis", "duration_ms": 2},
        {"step": 1, "type": "tool_call", "label": "get_statistics", "input": {"period": "month"}, "duration_ms": 45},
        {"step": 2, "type": "tool_result", "label": "get_statistics result", "output": {"total_spend": 2340.50, ...}},
        {"step": 3, "type": "llm_call", "label": "Synthesizing response", "duration_ms": 3200},
        {"step": 4, "type": "llm_response", "label": "Response ready", "output": "Your top category is..."}
      ],
      "total_duration_ms": 3247
    }
  }
  ```

#### 11b — Frontend: Trace Viewer Component

- [ ] **11.5** Add `AgentTrace` TypeScript types to `src/types/index.ts`
- [ ] **11.6** Build `AgentTracePanel` component (`src/components/AgentTracePanel.tsx`)
  - Collapsible panel that appears below every chat response
  - Header row: agent badge (color-coded: blue = Analysis, purple = Subscription) + total duration chip
  - Routing decision row: shows the orchestrator's reason in plain English
  - Timeline of steps — each step is a row with:
    - Icon: wrench (tool_call), database (tool_result), cpu (llm_call), check (llm_response)
    - Label + duration badge (e.g. `45 ms`)
    - Expandable section showing raw input/output JSON (use `<pre>` with syntax highlight)
  - Collapsed by default; click "Show trace" to expand
- [ ] **11.7** Wire `AgentTracePanel` into `ChatWindow` — render it after each assistant message bubble
- [ ] **11.8** Add a global "Show traces" toggle in the chat header (localStorage persisted) — when off, trace panels are hidden but data is still fetched

---

## DAY 3 — A2A Protocol (Agent-to-Agent)

### Phase 12: Learn A2A Protocol (30 min)

Google's open A2A protocol lets agents on different frameworks/hosts discover and call each other over HTTP — the "inter-agent API" that MCP is for tools.

- [ ] **12.1** Read the A2A spec — `https://google.github.io/A2A/` and skim the Python SDK at `https://github.com/google/a2a-python`
- [ ] **12.2** Understand key concepts:
  - **Agent Card** (`/.well-known/agent.json`) — the agent's self-description (name, skills, endpoint, auth)
  - **Task** — a unit of work sent from a client agent to a remote agent (has ID, state machine: submitted → working → completed/failed)
  - **Message / Part** — structured turn inside a task (TextPart, FilePart, DataPart)
  - **Streaming** — server-sent events (SSE) for incremental responses
  - **Push notifications** — webhook callbacks for async task completion

### Phase 13: Expose Analysis Agent as an A2A Server (45 min)

Convert `analysis_agent` into a discoverable A2A service so any A2A-compliant client can call it.

- [ ] **13.1** Install the A2A Python SDK — add `a2a-sdk` to `pyproject.toml`, run `uv sync`
- [ ] **13.2** Create `src/a2a/analysis_server.py`
  - Implement `TaskHandler` that calls `run_analysis(task.message.text)`
  - Serve `/.well-known/agent.json` (Agent Card: name, description, skills)
  - Mount on port `7201` alongside the existing FastAPI app
- [ ] **13.3** Create `src/a2a/subscription_server.py`
  - Same pattern for the Subscription Agent on port `7202`
- [ ] **13.4** Test Agent Cards are reachable:
  ```bash
  curl http://localhost:7201/.well-known/agent.json
  curl http://localhost:7202/.well-known/agent.json
  ```

### Phase 14: A2A Client — Orchestrator Calls Remote Agents (30 min)

Replace direct Python function calls in the orchestrator with A2A HTTP calls, simulating a real multi-agent mesh.

- [ ] **14.1** Create `src/a2a/client.py` — thin A2A task client (send message, poll/stream result)
- [ ] **14.2** Update `src/agents/orchestrator.py`
  - Add `use_a2a: bool` flag (default `False` so existing tests still pass)
  - When `use_a2a=True`: discover agent via Agent Card URL, send A2A task, await result
- [ ] **14.3** Test end-to-end A2A call:
  ```bash
  uv run python -c "
  import asyncio
  from src.agents.orchestrator import run
  r, agent, reason = asyncio.run(run('What subscriptions am I paying?', use_a2a=True))
  print(agent, reason)
  print(r)
  "
  ```
- [ ] **14.4** Add A2A agent URLs to `.env.example`:
  ```env
  A2A_ANALYSIS_AGENT_URL=http://localhost:7201
  A2A_SUBSCRIPTION_AGENT_URL=http://localhost:7202
  ```

---

## Stretch Goals (Post Day 2)

- [ ] **S1** Add `categorize_transaction` MCP tool that uses LLM to infer category on ingest
- [ ] **S2** Export filtered transactions as CSV from the UI
- [ ] **S3** Add date range picker to stats dashboard
- [ ] **S4** Implement a third agent: **Budget Agent** that compares spending vs user-defined budgets
- [ ] **S5** Add Anthropic prompt caching to Analysis Agent (cache the system prompt)
- [ ] **S6** Write the GitBook article documenting what you built

---

## Notes

_Add your own notes here as you build:_

-
-
-
