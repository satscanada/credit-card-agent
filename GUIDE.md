# GUIDE.md — Complete Learning Guide
## Personal Credit Card Agent: 2-Day, 6-Hour Hands-On Course

---

## How to Use This Guide

This is a learning-first guide. Every section explains **what** you are building, **why** the technology works that way, and **how** to build it. Expect to spend roughly equal time reading (understanding) and building (doing).

**Claude Code workflow for each task:**
1. Read the concept section here
2. Open Claude Code
3. Say: _"I'm on task X.X in TODO.md. Here is the relevant context from CLAUDE.md: [paste section]. Build this now."_
4. Review the generated code — understand it before running it

---

## Pre-Course Setup Checklist

Before Day 1, ensure you have:

- [ ] Docker Desktop running
- [ ] Python 3.12+ installed (`python --version`)
- [ ] Node.js 18+ installed (`node --version`)
- [ ] `uv` installed (`curl -LsSf https://astral.sh/uv/install.sh | sh`)
- [ ] API keys ready — only two keys are needed:
  - **Voyage AI** (embeddings) — free key at `https://dash.voyageai.com` (50M tokens/month free)
  - **LiteLLM** — single key for all model access (Gemini + Claude Haiku both go through LiteLLM)
- [ ] `.env.example` copied to `.env` with both keys filled in (task 1.6a–1.7)
- [ ] A code editor with Claude Code (VS Code + extension, or Cursor)

**Key note:** All LLM access — both Gemini Flash (primary) and Claude Haiku (fallback) — routes through LiteLLM. You do **not** need a `GOOGLE_API_KEY` or `ANTHROPIC_API_KEY` in your project. LiteLLM handles provider auth internally. This is the whole point of using LiteLLM as a gateway.

---

# DAY 1 — Building the Foundation

**Goal:** By end of Day 1 you have data flowing from a CSV file into PostgreSQL with vector embeddings, queryable via 4 MCP tools, with models accessible through LiteLLM.

---

## Hour 1, Part A: Environment Setup (30 min)

### Concept: Why `uv` Instead of `pip`?

`uv` is a Rust-based Python package manager that is 10-100× faster than pip and includes a built-in virtual environment manager. For learning projects it means less time fighting dependency resolution and more time building.

Key commands you will use:
```bash
uv init my-project          # create project
uv add package-name         # add dependency (updates pyproject.toml)
uv sync                     # install all dependencies
uv run python script.py     # run in the managed venv
uv run uvicorn app:app      # same, but for web servers
```

### Concept: Why Docker for PostgreSQL?

Installing PostgreSQL with the `pgvector` extension manually is error-prone across operating systems. The `pgvector/pgvector:pg16` Docker image ships with the extension pre-built — you get a production-compatible vector database in 30 seconds.

### Build Steps

**Step 1.5 — docker-compose.yml explained:**
```yaml
services:
  db:
    image: pgvector/pgvector:pg16   # Pre-built pgvector extension
    environment:
      POSTGRES_DB: creditcard_agent
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: password   # Fine for local dev
    ports:
      - "5432:5432"               # Expose to host machine
    volumes:
      - pgdata:/var/lib/postgresql/data  # Persist data between restarts
volumes:
  pgdata:                           # Named volume (Docker manages path)
```

**Step 1.8 — Settings pattern with pydantic-settings:**
```python
# src/core/config.py
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    database_url: str
    voyage_ai_api_key: str                           # Voyage AI — for embeddings only
    litellm_api_key: str                             # LiteLLM — single key for all model access
    litellm_api_base: str = ""                       # LiteLLM proxy URL — leave empty for SDK direct
    litellm_model: str = "gemini/gemini-2.5-flash-preview-04-17"
    litellm_fallback_model: str = "claude/claude-haiku-4-5"
    mcp_server_url: str = "http://localhost:8001"

    class Config:
        env_file = ".env"

settings = Settings()
```
This pattern reads from `.env` automatically. Never pass settings as constructor arguments — always read from `settings.field_name`.

> **Why no `GOOGLE_API_KEY` or `ANTHROPIC_API_KEY`?** All model calls go through LiteLLM, which manages provider credentials internally. Your app only needs to know the LiteLLM key — not the keys of every underlying provider. This is the core value of using LiteLLM as a gateway: one credential, many models.
>
> **Why two model fields?** `litellm_model` is the primary (Gemini Flash). `litellm_fallback_model` is the automatic failover (Claude Haiku). Splitting them into separate env vars means you can swap either independently without touching code.

---

## Hour 1, Part B: Database Schema + pgvector (30 min)

### Concept: What is pgvector?

`pgvector` is a PostgreSQL extension that adds a native `vector` data type and similarity search operators. You store a list of floats (an embedding) alongside your regular data. Then you query: _"find the 10 rows whose embedding is most similar to this query embedding"_.

This is how semantic search works. The key insight: **words that mean similar things end up near each other in vector space**. "Netflix subscription" and "streaming service" will have embeddings close together even though they share no words.

The two operators you need:
```sql
-- Cosine similarity (best for text embeddings — use this one)
SELECT * FROM transactions ORDER BY embedding <=> query_embedding LIMIT 10;

-- L2 / Euclidean distance
SELECT * FROM transactions ORDER BY embedding <-> query_embedding LIMIT 10;
```

### Concept: IVFFlat Index

Without an index, every similarity search does a full table scan — comparing your query against every row. For 10,000 transactions that is fine. For 1M+ rows it becomes slow.

IVFFlat (Inverted File with Flat compression) partitions the vector space into `lists` clusters. Search only examines the nearest clusters, not all rows.

```sql
CREATE INDEX ON transactions
USING ivfflat (embedding vector_cosine_ops)
WITH (lists = 100);
```

**Rule of thumb:** `lists = sqrt(number_of_rows)`. For 10,000 rows, use 100. Build the index AFTER inserting data — building on an empty table produces a useless index.

### Build Steps

**Step 2.2 — Transaction ORM model:**
```python
# src/core/models.py
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy import String, Numeric, Date, DateTime, func
from pgvector.sqlalchemy import Vector
from uuid import UUID, uuid4
import datetime

class Base(DeclarativeBase):
    pass

class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    bank_name: Mapped[str] = mapped_column(String(100))
    card_type: Mapped[str] = mapped_column(String(20))
    date: Mapped[datetime.date] = mapped_column(Date)
    amount: Mapped[float] = mapped_column(Numeric(10, 2))
    description: Mapped[str]
    embedding: Mapped[list[float]] = mapped_column(Vector(1024), nullable=True)
    category: Mapped[str] = mapped_column(String(100), nullable=True)
    upload_id: Mapped[UUID]
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
```

**Step 2.6 — Why you must manually add the extension to Alembic:**
Alembic's `autogenerate` does not know about PostgreSQL extensions. You must add this manually at the top of your migration's `upgrade()` function:
```python
def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    # ... rest of autogenerated code
```

---

## Hour 2, Part A: CSV Ingestion + Voyage AI Embeddings (45 min)

### Concept: Why Voyage AI for Embeddings?

Embedding models convert text into dense vectors. Voyage AI's `voyage-3` model is purpose-built for retrieval — it outperforms OpenAI's `text-embedding-3-large` on MTEB benchmarks for document search tasks.

The key distinction in the Voyage API:
```python
# input_type="document" → use when STORING text (at index time)
client.embed(descriptions, model="voyage-3", input_type="document")

# input_type="query" → use when SEARCHING (at query time)
client.embed([user_query], model="voyage-3", input_type="query")
```

This asymmetric embedding (different encoding for documents vs queries) improves retrieval accuracy significantly. Always use the right `input_type` for the right context.

### Concept: Batch Embedding

Voyage AI's API has rate limits: 300 requests/minute on the free tier. If you call the API once per transaction row, a 300-row CSV will hit rate limits.

Solution: batch your texts into groups of 128 and make one API call per batch:
```python
def batch_embed(texts: list[str]) -> list[list[float]]:
    BATCH_SIZE = 128
    all_embeddings = []
    for i in range(0, len(texts), BATCH_SIZE):
        batch = texts[i:i + BATCH_SIZE]
        result = client.embed(batch, model="voyage-3", input_type="document")
        all_embeddings.extend(result.embeddings)
    return all_embeddings
```

300 rows = 3 API calls instead of 300. Rate limit safe.

### Concept: CSV Validation Strategy

Reject the whole file if any row fails — this prevents partial ingestion which is harder to reason about than a clean failure. Return structured errors so the user knows exactly what to fix:

```python
{"row": 15, "field": "card_type", "error": "Invalid value 'MC'. Must be Visa, Mastercard, Amex, or Discover"}
{"row": 23, "field": "date", "error": "Invalid date format '01/15/2024'. Use YYYY-MM-DD"}
```

---

## Hour 2, Part B: MCP Server — 4 Tools (45 min)

### Concept: What is MCP (Model Context Protocol)?

MCP is an open standard by Anthropic for connecting AI models to external tools and data sources. Think of it as a standardised REST API specifically designed for LLMs.

Without MCP, every AI application reinvents its own tool-calling interface. With MCP, you build a server once and any MCP-compatible AI client (Claude, any ADK agent, any LiteLLM-powered agent) can discover and call your tools.

**MCP server anatomy:**
```
MCP Server
├── /tools          → GET: list all available tools with JSON schemas
├── /tools/{name}   → POST: call a specific tool
└── /health         → GET: server status
```

Each tool definition has:
1. **Name**: snake_case identifier
2. **Description**: what the tool does (LLMs read this to decide when to use it)
3. **Input schema**: JSON Schema / Pydantic model
4. **Output schema**: what the tool returns

The description is critical — write it for the LLM, not for humans. Be specific about when to use it.

### Concept: Tool Design Principles

**Single responsibility**: each tool does one thing. `query_transactions` filters; `get_statistics` aggregates; `search_similar` does semantic search; `detect_subscriptions` runs heuristics. Do not combine them.

**Typed inputs/outputs**: use Pydantic for every tool. This gives you free validation, OpenAPI docs, and LLMs can use the schema to call tools correctly.

**Meaningful defaults**: `limit: int = 10` for search, `confidence_threshold: float = 0.7` for subscriptions. Defaults should represent the most common useful case.

### Build the `detect_subscriptions` Heuristic

This is the most algorithmically interesting tool. Here is the logic:

```python
from collections import defaultdict
from statistics import median, stdev

def detect_subscriptions(confidence_threshold: float = 0.7):
    # 1. Fetch all positive-amount transactions ordered by description, date
    # 2. Group by normalised description (lowercase, strip whitespace)
    groups = defaultdict(list)
    for txn in all_transactions:
        key = txn.description.lower().strip()
        groups[key].append(txn)

    subscriptions = []
    for desc, txns in groups.items():
        if len(txns) < 2:
            continue  # Need at least 2 occurrences

        # 3. Calculate interval between consecutive dates
        dates = sorted(t.date for t in txns)
        intervals = [(dates[i+1] - dates[i]).days for i in range(len(dates)-1)]
        median_interval = median(intervals)

        # 4. Check if interval is monthly-ish (25–35 days)
        if not (25 <= median_interval <= 35):
            continue

        # 5. Check amount consistency (< 5% variance)
        amounts = [float(t.amount) for t in txns]
        if len(amounts) > 1:
            cv = stdev(amounts) / median(amounts)  # coefficient of variation
            if cv > 0.05:
                continue

        # 6. Calculate confidence based on consistency
        interval_variance = stdev(intervals) / median_interval if len(intervals) > 1 else 0
        confidence = max(0.0, 1.0 - interval_variance)

        if confidence >= confidence_threshold:
            next_expected = dates[-1] + timedelta(days=int(median_interval))
            subscriptions.append({
                "description": desc,
                "amount": median(amounts),
                "frequency": "monthly",
                "occurrences": len(txns),
                "next_expected_date": next_expected.isoformat(),
                "confidence": round(confidence, 2),
            })

    return subscriptions
```

---

## Hour 3: LiteLLM Configuration (30 min)

### Concept: Why LiteLLM?

LiteLLM is a proxy/router that gives every LLM provider the same OpenAI-compatible API. You write your agent code once against the standard interface, and you can swap models by changing a string.

Without LiteLLM:
```python
# Gemini-specific code
genai.GenerativeModel("gemini-2.5-flash-preview-04-17").generate_content(...)

# Claude-specific code
anthropic_client.messages.create(model="claude-haiku-4-5", ...)
```

With LiteLLM:
```python
# Same code for both — just change the model string
litellm.completion(model="gemini/gemini-2.5-flash-preview-04-17", messages=[...])
litellm.completion(model="claude/claude-haiku-4-5", messages=[...])
```

The model string format is `provider/model-name`. LiteLLM handles all API differences — request format, auth headers, response parsing.

**This project uses:**
- Primary: `gemini-3-flash-preview` — fast, capable (model name as registered in your LiteLLM proxy)
- Fallback: `claude-haiku-4-5` — activates automatically if Gemini returns an error
- Both are proxy-side names. The `_proxy_model()` helper in `litellm_config.py` prepends `openai/` at call time to force OpenAI-compatible routing through the proxy.

LiteLLM's built-in fallback pattern:
```python
response = await litellm.acompletion(
    model=settings.litellm_model,
    fallbacks=[settings.litellm_fallback_model],
    messages=messages,
)
```
Pass `fallbacks` as a list — LiteLLM tries them in order on failure. No manual try/except needed.

### Concept: Retry Logic and Fallbacks

LLM APIs fail transiently. LiteLLM handles both retries and model fallbacks natively:

```python
import litellm
from src.core.config import settings

async def call_model(messages: list[dict]) -> str:
    response = await litellm.acompletion(
        model=settings.litellm_model,
        fallbacks=[settings.litellm_fallback_model],  # auto-switches to Haiku if Gemini fails
        num_retries=3,                                 # retries before trying fallback
        messages=messages,
        max_tokens=2048,
    )
    return response.choices[0].message.content
```

`num_retries=3` retries the primary model on transient errors. If all retries fail, LiteLLM automatically switches to the fallback model. You get both retry logic AND model redundancy in one call.

---

# DAY 2 — Agents + UI

**Goal:** By end of Day 2 you have two working AI agents, a REST API, and a functional Next.js UI — all integrated end-to-end.

---

## Hour 4, Part A: Google ADK — Analysis Agent (45 min)

### Concept: What is Google ADK?

Google ADK (Agent Development Kit) is an open-source Python framework for building multi-agent AI systems. It provides:

1. **Agent**: a single LLM + system prompt + tools
2. **Runner**: executes an agent turn (handles the tool-call loop)
3. **Session**: maintains conversation state
4. **Orchestration**: routes between agents, supports parallel and sequential patterns

**Why ADK over raw LLM API calls?**
The tool-call loop (call LLM → LLM requests tool → run tool → send result back → LLM responds) is boilerplate you would write yourself. ADK handles this loop for you. Focus on what your agent does, not the mechanics of tool calling.

### Concept: The Agent Tool-Call Loop

When an LLM is given tools, it does not call them directly — it outputs structured JSON requesting a tool call. Your code must:
1. Detect that the LLM wants to call a tool
2. Actually run the tool
3. Send the result back to the LLM
4. Loop until the LLM gives a final text response

ADK's `Runner` does this loop automatically. Understanding this loop helps you debug when agents get stuck or call tools incorrectly.

```
User message
    ↓
LLM (with tools in context)
    ↓
"I need to call get_statistics" (tool_use response)
    ↓
Runner calls get_statistics()
    ↓
Runner sends result back to LLM
    ↓
LLM synthesises final answer
    ↓
User sees response
```

### Concept: System Prompt Engineering for Agents

The system prompt shapes every response the agent gives. For specialised agents, be explicit about:

1. **Role**: "You are a personal finance analyst specialising in credit card transaction analysis."
2. **Scope**: "You only analyse data that exists in the transaction database. Never make up or estimate numbers."
3. **Format**: "Always format currency as CAD. Always cite the specific transactions supporting your conclusions."
4. **Categories**: Define the 8 categories explicitly so the agent uses consistent labelling.

```python
ANALYSIS_AGENT_SYSTEM_PROMPT = """
You are a personal finance analyst for a Canadian user's credit card transactions.

ROLE:
- Analyse spending patterns, identify trends, and answer questions about transaction history
- Only use data returned by your tools — never invent or estimate figures

FORMAT RULES:
- Format all currency as CAD (e.g., "$45.67 CAD")
- When citing transactions, include date, amount, and description
- Group spending into exactly these categories:
  Food & Dining | Transportation | Entertainment | Subscriptions |
  Shopping | Utilities | Healthcare | Other

BEHAVIOUR:
- If asked about future predictions, decline and explain you only have historical data
- If a query is ambiguous about time period, default to the last 30 days and say so
- Always call get_statistics before answering summary questions
"""
```

### Build the Analysis Agent

```python
# src/agents/analysis_agent.py
from google.adk.agents import Agent
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from src.core.mcp_client import MCPClient
from src.core.litellm_config import LITELLM_MODEL

mcp = MCPClient()

def make_analysis_tools():
    """Wrap MCP tools as ADK-compatible callables."""
    async def query_transactions(**kwargs):
        return await mcp.call("query_transactions", kwargs)

    async def get_statistics(**kwargs):
        return await mcp.call("get_statistics", kwargs)

    async def search_similar(**kwargs):
        return await mcp.call("search_similar", kwargs)

    return [query_transactions, get_statistics, search_similar]

analysis_agent = Agent(
    name="analysis_agent",
    model=LITELLM_MODEL,
    system_prompt=ANALYSIS_AGENT_SYSTEM_PROMPT,
    tools=make_analysis_tools(),
)

async def run_analysis(query: str, session_id: str = "default") -> str:
    runner = Runner(
        agent=analysis_agent,
        session_service=InMemorySessionService(),
        app_name="credit_card_agent",
    )
    async for event in runner.run_async(
        user_id="user", session_id=session_id,
        new_message={"role": "user", "content": query}
    ):
        if event.is_final_response():
            return event.content.text
    return "No response generated"
```

---

## Hour 4, Part B: Google ADK — Subscription Agent (45 min)

### Concept: Agent Specialisation vs General Agent

You could build one general-purpose agent that handles both analysis and subscription detection. So why two agents?

**Separation of concerns**: each agent has a focused system prompt, a smaller tool set, and a clear goal. This makes each agent easier to test, debug, and improve independently.

**Prompt clarity**: the Analysis Agent's system prompt does not need to know the 35-day window rule. The Subscription Agent does not need to know about the 8 spending categories. Focused prompts produce better results than general-purpose ones.

**Real-world pattern**: in production systems, agent specialisation is the norm. A bank might have a Fraud Agent, a Spending Agent, a Savings Agent — each with domain expertise encoded in its prompt.

### Concept: The Orchestrator Pattern

The orchestrator's job is intent classification: deciding which agent should handle a given query. Two approaches:

**Keyword-based (what you will build):** fast, deterministic, debuggable
```python
SUBSCRIPTION_KEYWORDS = {"subscription", "recurring", "membership", "monthly charge", "repeat"}

def classify_intent(query: str) -> str:
    q = query.lower()
    if any(kw in q for kw in SUBSCRIPTION_KEYWORDS):
        return "subscription"
    return "analysis"
```

**LLM-based:** more accurate for ambiguous queries, but slower and adds cost. For a learning project, start with keyword-based and note it as a stretch goal to upgrade.

---

## Hour 5: FastAPI REST Layer (30 min)

### Concept: Why a Separate REST Layer?

Your agents and MCP server are not directly accessible from the browser (wrong ports, no CORS, no session management). The REST API is the clean boundary between:

- **Frontend** (what the user sees) ← HTTP/JSON → **API** (what the frontend talks to) ← Python function calls → **Agents + MCP** (where the logic lives)

This separation means you could later add mobile apps, webhooks, or third-party integrations without changing agent code.

### Concept: File Upload with FastAPI

FastAPI handles multipart file uploads natively:
```python
from fastapi import UploadFile, File

@router.post("/upload")
async def upload_csv(file: UploadFile = File(...)):
    if not file.filename.endswith(".csv"):
        raise HTTPException(400, "File must be a CSV")

    contents = await file.read()
    # Parse as string
    csv_text = contents.decode("utf-8")
    # ... validate and ingest
```

Key considerations:
- Set a max file size (e.g., 5MB) to prevent abuse
- Always read the file fully into memory before parsing — don't stream CSVs for this use case
- Return the `upload_id` so the frontend can reference this batch

### Concept: Streaming Chat Responses

For better UX, stream the agent's response as it generates rather than waiting for the full response. FastAPI's `StreamingResponse` + server-sent events (SSE):

```python
from fastapi.responses import StreamingResponse

@router.post("/chat/stream")
async def chat_stream(request: ChatRequest):
    async def generate():
        async for chunk in agent_stream(request.message):
            yield f"data: {chunk}\n\n"  # SSE format

    return StreamingResponse(generate(), media_type="text/event-stream")
```

For this learning project, non-streaming is fine. Add streaming as a stretch goal.

---

## Hour 6: Next.js Frontend (45 min + 15 min integration)

### Concept: App Router Architecture

Next.js 14 App Router organises pages as folders:
```
app/
├── page.tsx             → route: /
├── upload/
│   └── page.tsx         → route: /upload
├── transactions/
│   └── page.tsx         → route: /transactions
└── chat/
    └── page.tsx         → route: /chat
```

Server components (default) render on the server — use them for data fetching. Client components (`"use client"` at top) run in the browser — use them for interactivity (event handlers, state, hooks).

### Concept: API Client Pattern

Never `fetch` directly in components. Create a typed API client:

```typescript
// src/lib/api.ts
const BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"

export async function uploadCSV(file: File) {
    const form = new FormData()
    form.append("file", file)
    const res = await fetch(`${BASE}/api/upload`, { method: "POST", body: form })
    if (!res.ok) throw new Error(await res.text())
    return res.json() as Promise<UploadResult>
}

export async function getTransactions(page = 1, filters?: TransactionFilters) {
    const params = new URLSearchParams({ page: String(page), ...filters })
    const res = await fetch(`${BASE}/api/transactions?${params}`)
    return res.json() as Promise<PaginatedTransactions>
}

export async function chat(message: string) {
    const res = await fetch(`${BASE}/api/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message }),
    })
    return res.json() as Promise<ChatResponse>
}
```

Benefits: one place to change the base URL, type safety everywhere, easy to mock in tests.

### Building the Chat Component

```tsx
// src/components/ChatWindow.tsx
"use client"
import { useState } from "react"
import { chat } from "@/lib/api"

type Message = { role: "user" | "assistant"; content: string; agent?: string }

export function ChatWindow() {
    const [messages, setMessages] = useState<Message[]>([])
    const [input, setInput] = useState("")
    const [loading, setLoading] = useState(false)

    async function send() {
        if (!input.trim()) return
        const userMsg: Message = { role: "user", content: input }
        setMessages(prev => [...prev, userMsg])
        setInput("")
        setLoading(true)

        const { response, agent } = await chat(input)
        setMessages(prev => [...prev, { role: "assistant", content: response, agent }])
        setLoading(false)
    }

    return (
        <div className="flex flex-col h-full">
            <div className="flex-1 overflow-y-auto p-4 space-y-3">
                {messages.map((m, i) => (
                    <div key={i} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
                        <div className={`rounded-lg px-4 py-2 max-w-[75%] ${
                            m.role === "user" ? "bg-blue-600 text-white" : "bg-gray-100 text-gray-900"
                        }`}>
                            {m.agent && <span className="text-xs text-gray-500 block mb-1">{m.agent}</span>}
                            <p className="text-sm">{m.content}</p>
                        </div>
                    </div>
                ))}
                {loading && <div className="text-gray-400 text-sm">Thinking...</div>}
            </div>
            <div className="border-t p-4 flex gap-2">
                <input
                    value={input}
                    onChange={e => setInput(e.target.value)}
                    onKeyDown={e => e.key === "Enter" && send()}
                    placeholder="Ask about your transactions..."
                    className="flex-1 border rounded-lg px-3 py-2 text-sm"
                />
                <button onClick={send} className="bg-blue-600 text-white px-4 py-2 rounded-lg text-sm">
                    Send
                </button>
            </div>
        </div>
    )
}
```

---

## Phase 11: Agent Orchestration Trace UI (45 min)

### Concept: Why Make the Agent Pipeline Visible?

When your chat interface says "Your top category is Food & Dining at $450", you have no idea:
- Did the orchestrator call the Analysis Agent or the Subscription Agent?
- Did it call `get_statistics` or `search_similar` (or both)?
- What did the tool actually return before the LLM summarised it?
- Which step took 4 of the 5 seconds?

Without visibility, debugging is guesswork and learning is superficial. The trace UI solves this: every chat response exposes a collapsible timeline showing each hop in the pipeline.

This mirrors how production observability tools work — OpenTelemetry spans, LangSmith traces, and similar systems all record each step in an agent's execution. You are building a lightweight version of that concept.

### Concept: Structured Trace Emission

The key design choice: emit the trace from inside the orchestrator and agents, not as a post-hoc log. Each step is appended as it executes:

```
Step 0  orchestrator    "Routing query"           → "analysis"       2ms
Step 1  tool_call       "get_statistics"          input: {period: month}   45ms
Step 2  tool_result     "get_statistics result"   output: {total: 2340.50}
Step 3  llm_call        "Synthesising response"                      3200ms
Step 4  llm_response    "Response ready"          output: "Your top..."
─────────────────────────────────────────────────────────────────────
                                                  Total: 3247ms
```

The `AgentTrace` Pydantic model captures this list. The REST API returns it alongside the response. The frontend renders it.

### Concept: The AgentTracePanel Component

The UI component follows two design principles:
1. **Non-intrusive by default** — collapsed, shows only agent badge + total time. Most queries you will not need to inspect.
2. **Fully detailed when expanded** — each step has its label, duration, and expandable raw JSON. Nothing is hidden.

```
┌─ [Analysis Agent]  3.2s  ▾ Show trace ──────────────────────────┐
│  Routing: "Query contains spending/category keywords"            │
│  ✓ orchestrator       Routing query                    2ms       │
│  ⚙ tool_call          get_statistics    {period:month} 45ms      │
│  📄 tool_result        get_statistics result         ▸ expand    │
│  🤖 llm_call           Synthesising response           3,200ms   │
│  ✓ llm_response        Response ready               ▸ expand    │
└──────────────────────────────────────────────────────────────────┘
```

The global "Show traces" toggle (localStorage) lets you turn all trace panels on or off without changing agent behaviour. The data is always fetched — only the UI rendering is toggled.

---

## Debugging Guide

### Problem: pgvector similarity search returns wrong results
**Cause:** Using `<->` (L2 distance) instead of `<=>` (cosine distance)
**Fix:** Change operator to `<=>` in your SQL query

### Problem: Voyage AI embeddings differ for same text
**Cause:** Using `input_type="document"` for queries (or vice versa)
**Fix:** Always use `input_type="query"` for search queries, `input_type="document"` for stored data

### Problem: LiteLLM routes to Vertex AI even though you set `LITELLM_API_BASE`
**Cause:** LiteLLM SDK recognises `gemini-*` and `claude-*` model strings and hard-routes them to their native providers (Vertex AI / Anthropic) regardless of `api_base`. The proxy URL is silently ignored.
**Fix:** Prefix the model name with `openai/` before passing to `acompletion()`. This switches routing to OpenAI-compatible mode, which respects `api_base` and hits your proxy. The proxy then handles the actual provider routing.
```python
# Wrong — SDK ignores api_base and goes to Vertex AI directly
await litellm.acompletion(model="gemini-3-flash-preview", ...)

# Correct — routes through proxy at LITELLM_API_BASE
await litellm.acompletion(model="openai/gemini-3-flash-preview", api_base=proxy_url, ...)
```
The `_proxy_model()` helper in `src/core/litellm_config.py` does this automatically.

### Problem: LiteLLM returns 401 / "authentication failed"
**Cause:** `LITELLM_API_KEY` is missing or incorrect in `.env`
**Fix:** Check your LiteLLM key is set correctly. Note: you do NOT need `GOOGLE_API_KEY` or `ANTHROPIC_API_KEY` in your project — those are managed by LiteLLM internally, not by your app

### Problem: Google ADK "event loop already running" error
**Cause:** Calling `asyncio.run()` inside FastAPI (which is already async)
**Fix:** Use `await runner.run_async(...)` directly — never wrap in `asyncio.run()`

### Problem: CSV upload silently fails
**Cause:** FastAPI's default request size limit is 1MB
**Fix:** Add `@app.middleware` to increase the limit, or use `python-multipart` settings

### Problem: pgvector IVFFlat index not used by query planner
**Cause:** Table has too few rows (< 1000) for the index to be beneficial
**Fix:** For testing, add `SET enable_seqscan = OFF;` in your session, or just accept sequential scan for small datasets

### Problem: Next.js CORS errors
**Cause:** FastAPI CORS middleware not configured
**Fix:**
```python
from fastapi.middleware.cors import CORSMiddleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)
```

---

## What You Learned (Day 2 Retrospective)

By completing this project, you have hands-on experience with:

**MCP Server**
- How MCP tools are defined, typed, and exposed
- Why tool descriptions matter for LLM comprehension
- How to build a tool that combines relational + vector queries

**pgvector Knowledge Base**
- How vector embeddings enable semantic search
- The document/query distinction in Voyage AI
- IVFFlat index tuning
- Combining vector search with SQL filters

**Google ADK**
- Agent construction: model + system prompt + tools
- The tool-call loop and how ADK automates it
- Agent specialisation vs general-purpose agents
- The orchestrator pattern for routing between agents

**LiteLLM**
- Model-agnostic agent code with provider prefix conventions
- Native fallback chaining (Gemini Flash → Claude Haiku)
- Built-in retry + fallback in a single `acompletion` call

**Architecture Patterns**
- MCP as a tool abstraction boundary
- REST API as the frontend/backend boundary
- Batch processing for API rate limit compliance
- Reject-all-or-nothing CSV validation

**Observability**
- Structured trace emission from orchestrator and agents
- `AgentTrace` as a first-class data model (not a log afterthought)
- Why visibility into tool inputs/outputs is essential for debugging agents
- The `openai/` prefix pattern for forcing LiteLLM proxy routing

---

## Next Learning Steps

1. **Test the fallback** — temporarily set an invalid `LITELLM_MODEL` (e.g. a non-existent model name), confirm LiteLLM automatically switches to Claude Haiku, then restore it
2. **Add prompt caching** — if your LiteLLM setup supports it, cache the agent system prompts to reduce token costs on repeated queries
3. **Add a third agent** — build a Budget Agent that accepts monthly budget limits and compares actuals
4. **Production-ready MCP** — add OAuth 2.1 authentication to the MCP server (reference MCP SDK 1.26.0 docs)
5. **Write the GitBook article** — document your architecture, decisions, and learnings for your public series

---

## Recommended Reading

- Anthropic MCP specification: `https://modelcontextprotocol.io/docs`
- Google ADK documentation: `https://google.github.io/adk-docs/`
- pgvector README: `https://github.com/pgvector/pgvector`
- Voyage AI docs: `https://docs.voyageai.com`
- LiteLLM docs: `https://docs.litellm.ai`
- Your own Finacle MCP Framework articles on GitBook (your earlier project is directly applicable here)
