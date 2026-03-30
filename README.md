# Personal Credit Card Agent

A hands-on learning project for mastering **agent architecture**, **MCP server development**, **pgvector knowledge bases**, and **Google ADK orchestration** — using credit card transaction analysis as the domain.

> This is a learning project, not a production system. Correctness and learnability matter more than scale.

---

## What You Will Learn

| Phase | Concept |
|---|---|
| 1–2 | Project scaffolding with `uv`, async SQLAlchemy, PostgreSQL + pgvector |
| 3 | CSV ingestion pipeline, Voyage AI vector embeddings (voyage-4, 1024 dims) |
| 4 | MCP server — 4 typed tools exposed over HTTP (FastAPI) |
| 5 | LiteLLM proxy configuration, model fallback, proxy routing trick |
| 6–7 | Google ADK agents (LlmAgent + FunctionTool), orchestrator with intent routing |
| 8 | FastAPI REST layer — upload, transactions, chat, stats endpoints |
| 9 | Next.js 14 App Router frontend — upload, table, chat, stats dashboard |
| 10 | End-to-end integration testing |
| 11 | Agent trace UI — visual timeline of every orchestration step |
| 12–14 | **A2A Protocol** — Agent-to-Agent HTTP communication (Google open standard) |

---

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│  Next.js Frontend (port 7103)                           │
│  Upload · Transactions · Chat · Stats · Trace UI        │
└───────────────────┬─────────────────────────────────────┘
                    │ HTTP
┌───────────────────▼─────────────────────────────────────┐
│  FastAPI REST API (port 7102)                           │
│  /api/upload  /api/chat  /api/transactions  /api/stats  │
└──────────┬───────────────────┬──────────────────────────┘
           │                   │
┌──────────▼──────┐   ┌────────▼────────────────────────┐
│  Google ADK     │   │  MCP Server (port 7101)          │
│  Orchestrator   │   │  query_transactions              │
│  ├ AnalysisAgent│──►│  get_statistics                  │
│  └ SubAgent     │   │  search_similar (pgvector)       │
│  (LiteLLM proxy)│   │  detect_subscriptions            │
└─────────────────┘   └─────────────┬────────────────────┘
                                     │
                       ┌─────────────▼──────────┐
                       │  PostgreSQL 16          │
                       │  + pgvector extension  │
                       │  port 6432             │
                       └────────────────────────┘
```

**LiteLLM proxy** (port 4000) sits between the agents and LLM providers:
- Primary: `gemini-2.5-flash-preview-04-17`
- Fallback: `claude-haiku-4-5`
- Critical: models are prefixed `openai/` via `_proxy_model()` to force proxy routing (see `src/core/litellm_config.py`)

---

## Prerequisites

| Tool | Version | Install |
|---|---|---|
| Python | 3.12+ | `brew install python@3.12` |
| uv | latest | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| Docker | latest | [docker.com](https://docker.com) |
| Node.js | 18+ | `brew install node` |
| LiteLLM proxy | running on 4000 | see §LiteLLM below |

---

## Resetting to Start Fresh (for learners)

If you cloned this repo and want to build everything yourself from Phase 1, reset the task list first so every task shows as pending:

```bash
# Mark every completed task [x] back to pending [ ]
sed -i '' 's/- \[x\]/- [ ]/g' TODO.md

# Verify — should show all [ ] lines, no [x]
grep -c '\- \[x\]' TODO.md   # expect 0
grep -c '\- \[ \]' TODO.md   # expect all tasks
```

Also wipe the database so you ingest data yourself:

```bash
# Drop and recreate the DB (keeps PostgreSQL running)
docker-compose down -v        # removes the pgdata volume
docker-compose up -d
uv run alembic upgrade head   # re-apply migrations
```

Then follow the Quickstart below from Step 1. Use `CLAUDE.md` as your guide — it explains every rule and decision. Work through `TODO.md` top-to-bottom, one task at a time.

---

## Quickstart (clone and run from scratch)

### 1. Clone and install

```bash
git clone <repo-url>
cd credit-card-agent
uv sync
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env and fill in real values:
#   VOYAGE_AI_API_KEY   — free key at https://dash.voyageai.com
#   LITELLM_API_KEY     — your LiteLLM proxy key
#   LITELLM_API_BASE    — http://127.0.0.1:4000 (local proxy)
```

### 3. Start PostgreSQL

```bash
docker-compose up -d
# Runs pgvector/pgvector:pg16 on port 6432
```

### 4. Apply database migrations

```bash
uv run alembic upgrade head
# Creates the transactions table with vector(1024) column and IVFFlat index
```

### 5. Ingest sample data

```bash
uv run python -m src.ingestion.ingestor tests/fixtures/sample_transactions.csv
# Ingests 859 rows with Voyage AI embeddings
# Contains 3 planted subscriptions: Netflix $15.99, Spotify $9.99, Gym $49.00
```

### 6. Start LiteLLM proxy (separate terminal)

```bash
# Install: pip install litellm[proxy]
# Create litellm_config.yaml with your model keys, then:
litellm --config litellm_config.yaml --port 4000
```

### 7. Start MCP + API servers

```bash
./server.sh start
# MCP server → http://localhost:7101
# API server → http://localhost:7102
./server.sh status
./server.sh logs
```

### 8. Start the frontend (Phase 9+)

```bash
cd frontend && npm install && npm run dev
# Frontend → http://localhost:7103
```

---

## Port Reference

| Service | Port | Command |
|---|---|---|
| PostgreSQL | 6432 | `docker-compose up -d` |
| LiteLLM proxy | 4000 | `litellm --config litellm_config.yaml` |
| MCP server | 7101 | `./server.sh start` |
| API server | 7102 | `./server.sh start` |
| Frontend | 7103 | `cd frontend && npm run dev` |

---

## Server Management

```bash
./server.sh start     # start MCP + API in background
./server.sh stop      # stop both
./server.sh restart   # stop + start
./server.sh status    # show running/stopped + PID
./server.sh logs      # tail both logs (Ctrl-C to exit)
./server.sh logs mcp  # tail MCP log only
./server.sh logs api  # tail API log only
```

Logs are written to `.logs/mcp.log` and `.logs/api.log`.

---

## API Endpoints (port 7102)

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Server health check |
| POST | `/api/upload` | Upload CSV (multipart/form-data, key=`file`) |
| GET | `/api/transactions` | List transactions (paginated, filterable) |
| GET | `/api/transactions/{id}` | Single transaction |
| POST | `/api/chat` | Chat with agents `{"message": "..."}` |
| GET | `/api/stats/summary` | Spending stats (`?period=month\|quarter\|year`) |
| GET | `/api/stats/subscriptions` | Detected subscriptions |

Import `credit-card-agent.postman_collection.json` into Postman to test all endpoints.

---

## MCP Tools (port 7101)

| Tool | Description |
|---|---|
| `query_transactions` | Filter transactions by date, bank, card type, amount |
| `get_statistics` | Spending totals, category breakdown, card breakdown |
| `search_similar` | Semantic similarity search via pgvector cosine distance |
| `detect_subscriptions` | Heuristic recurring-charge detection (25–35 day interval, <5% variance) |

---

## Key Files to Read

```
src/core/litellm_config.py   ← _proxy_model() trick — read this first
src/core/mcp_client.py       ← HTTP wrapper for all MCP tool calls
src/mcp_server/tools.py      ← 4 MCP tool implementations
src/agents/base_agent.py     ← ADK runner setup, run_agent() helper
src/agents/analysis_agent.py ← Analysis Agent with 3 tools
src/agents/subscription_agent.py ← Subscription Agent with 2 tools
src/agents/orchestrator.py   ← keyword-based intent routing
src/api/main.py              ← FastAPI app wiring
```

---

## Common Pitfalls

1. **`_proxy_model()` is mandatory** — never pass a raw model string to `litellm.acompletion()`. LiteLLM hard-routes `gemini-*` and `claude-*` to native providers, ignoring `api_base`. Prefix with `openai/` to force proxy routing.

2. **pgvector cosine search uses `<=>` not `<->`** — always use `<=>` with Voyage embeddings.

3. **asyncpg rejects `date >= varchar`** — always parse date query params to `datetime.date` before SQLAlchemy filters.

4. **asyncpg rejects `:param::vector`** — the `::` cast conflicts with `:` bind-param prefix. Inline the vector literal directly in the SQL string.

5. **Voyage AI rate limit** — max 300 RPM on free tier. Always batch embed (max 128 per call), never embed one-by-one in a loop.

6. **Google ADK async** — `Runner` is async. Never call it with `asyncio.run()` inside an already-running event loop; use `await`.

---

## Progress

See `TODO.md` for the full task list with completion status.
See `DEVELOPMENT_PLAN.md` for architecture decisions.
See `GUIDE.md` for concept explanations per phase.
