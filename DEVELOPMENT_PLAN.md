# Personal Credit Card Agent — Development Plan

## Project Overview

A 2-day, 6-hour hands-on learning project to master agent architecture, MCP server development, tool creation, and vector knowledge bases. The use case is a **Personal Credit Card Agent** that ingests transaction CSVs, stores them in PostgreSQL + pgvector, and exposes two specialised AI agents via Google ADK orchestration.

---

## Learning Objectives

By the end of this project you will be able to:

1. Build and register a custom **MCP server** with typed tools
2. Create and query a **pgvector knowledge base** using Voyage AI embeddings
3. Connect models through **LiteLLM** (abstraction layer over Claude, Gemini, etc.)
4. Orchestrate multi-agent workflows using **Google ADK**
5. Build a functional **Next.js UI** with CSV upload, transaction viewer, and chat interface
6. Write production-quality documentation with `CLAUDE.md` and `TODO.md`

---

## Technology Stack

| Layer | Technology | Purpose |
|---|---|---|
| Orchestration | Google ADK (Python) | Multi-agent coordination |
| Model Router | LiteLLM | Unified model API (Gemini/Claude) |
| LLM | Claude Sonnet (via LiteLLM) | Agent reasoning |
| Embeddings | Voyage AI `voyage-3` | Transaction semantic search |
| Vector DB | PostgreSQL 16 + pgvector | Embedding storage and search |
| MCP Server | Python + FastAPI | Custom tool exposure |
| Backend API | FastAPI (Python 3.12) | REST endpoints |
| Frontend | Next.js 14 + Tailwind CSS | UI (upload, viewer, chat) |
| ORM | SQLAlchemy 2 + Alembic | DB migrations |
| Runtime | uv + Python 3.12 | Fast dependency management |

---

## CSV Schema (Required Format)

```csv
bank_name,card_type,date,amount,description
RBC,Visa,2024-01-15,45.67,Grocery Store
TD,Mastercard,2024-01-16,-1200.00,Monthly Payment
CIBC,Visa,2024-01-17,12.99,Netflix Subscription
Scotiabank,Amex,2024-01-18,89.00,Gas Station
```

**Field rules:**
- `bank_name`: string, required (e.g., RBC, TD, CIBC, Scotiabank, BMO)
- `card_type`: enum — `Visa`, `Mastercard`, `Amex`, `Discover`
- `date`: `YYYY-MM-DD` format
- `amount`: decimal; positive = debit/charge, negative = credit/payment
- `description`: free text, max 255 chars

---

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────┐
│                    Next.js 14 Frontend                  │
│   [CSV Upload]  [Transaction Viewer]  [Chat Interface]  │
└───────────────────────┬─────────────────────────────────┘
                        │ HTTP
┌───────────────────────▼─────────────────────────────────┐
│                  FastAPI Backend (REST)                  │
│   /upload  /transactions  /chat  /stats                 │
└───────────────────────┬─────────────────────────────────┘
                        │
┌───────────────────────▼─────────────────────────────────┐
│              Google ADK Orchestrator                    │
│                                                         │
│   ┌──────────────────┐   ┌───────────────────────────┐  │
│   │  Analysis Agent  │   │  Subscription Agent       │  │
│   │  (usage patterns)│   │  (recurring detection)    │  │
│   └────────┬─────────┘   └────────────┬──────────────┘  │
└────────────┼────────────────────────  ┼ ────────────────┘
             │                          │
┌────────────▼──────────────────────────▼────────────────┐
│                  MCP Server (FastAPI)                   │
│   Tools: query_transactions, get_stats,                 │
│           search_similar, detect_subscriptions          │
└───────────────────────┬─────────────────────────────────┘
                        │
┌───────────────────────▼─────────────────────────────────┐
│              PostgreSQL 16 + pgvector                   │
│   transactions table + embeddings (Voyage AI)           │
└─────────────────────────────────────────────────────────┘
```

---

## Phase Breakdown

### Day 1 — Foundation (3 hours)

| # | Phase | Duration | Output |
|---|---|---|---|
| 1 | Environment Setup | 30 min | `.env`, docker-compose, DB running |
| 2 | Database Schema + pgvector | 30 min | Alembic migration applied |
| 3 | CSV Ingestion + Voyage AI Embeddings | 45 min | Transactions in DB with vectors |
| 4 | MCP Server (4 tools) | 45 min | MCP server running on :7101 |
| 5 | LiteLLM Configuration | 30 min | Models callable via unified API |

### Day 2 — Agents + UI (3+ hours)

| # | Phase | Duration | Output |
|---|---|---|---|
| 6 | Google ADK — Analysis Agent | 45 min | Spending pattern reports |
| 7 | Google ADK — Subscription Agent | 45 min | Recurring charge detection |
| 8 | FastAPI REST Layer | 30 min | /upload /chat /stats endpoints on :7102 |
| 9 | Next.js Frontend | 45 min | CSV upload + viewer + chat UI on :7103 |
| 10 | Integration Testing + Demo | 15 min | End-to-end working system |
| 11 | Agent Trace UI | 45 min | Visual orchestration timeline in chat |

---

## Project Directory Structure

```
credit-card-agent/
├── .env                          # Environment variables
├── .env.example                  # Template (commit this)
├── docker-compose.yml            # PostgreSQL + pgvector
├── pyproject.toml                # uv project config
├── CLAUDE.md                     # AI assistant context
├── TODO.md                       # Task tracking
├── DEVELOPMENT_PLAN.md           # This file
├── GUIDE.md                      # Learning guide
│
├── alembic/                      # DB migrations
│   ├── env.py
│   └── versions/
│       └── 001_initial_schema.py
│
├── src/
│   ├── core/
│   │   ├── config.py             # Settings (pydantic-settings)
│   │   ├── database.py           # SQLAlchemy engine + session
│   │   └── models.py             # ORM models
│   │
│   ├── ingestion/
│   │   ├── csv_parser.py         # CSV validation + parsing
│   │   └── embedder.py           # Voyage AI embedding generation
│   │
│   ├── mcp_server/
│   │   ├── main.py               # FastAPI MCP server (:8001)
│   │   ├── tools.py              # 4 MCP tools
│   │   └── schemas.py            # Tool input/output schemas
│   │
│   ├── agents/
│   │   ├── base_agent.py         # Shared ADK setup + MCP tool adapter
│   │   ├── orchestrator.py       # Intent routing + AgentTrace emission
│   │   ├── analysis_agent.py     # Spending pattern agent
│   │   └── subscription_agent.py # Subscription detection agent
│   │
│   └── api/
│       ├── main.py               # FastAPI REST API (:8000)
│       ├── routers/
│       │   ├── upload.py
│       │   ├── transactions.py
│       │   ├── chat.py
│       │   └── stats.py
│       └── schemas.py
│
└── frontend/
    ├── package.json
    ├── next.config.js
    ├── tailwind.config.js
    └── src/
        ├── app/
        │   ├── page.tsx              # Dashboard
        │   ├── upload/page.tsx       # CSV upload
        │   ├── transactions/page.tsx # Viewer
        │   └── chat/page.tsx         # Chat UI
        └── components/
            ├── TransactionTable.tsx
            ├── UploadDropzone.tsx
            ├── ChatWindow.tsx
            ├── StatsDashboard.tsx
            └── AgentTracePanel.tsx   # Phase 11 — orchestration trace viewer
```

---

## Environment Variables

```env
# Database
DATABASE_URL=postgresql://postgres:password@localhost:6432/creditcard_agent
PGVECTOR_DIMENSION=1024

# Voyage AI — embeddings only
VOYAGE_AI_API_KEY=your_voyage_ai_key
VOYAGE_MODEL=voyage-4

# LiteLLM — all model calls route through proxy at :4000
LITELLM_API_KEY=your_litellm_api_key
LITELLM_API_BASE=http://127.0.0.1:4000
LITELLM_MODEL=gemini-3-flash-preview        # proxy-side model name (no provider prefix)
LITELLM_FALLBACK_MODEL=claude-haiku-4-5     # proxy-side fallback model name

# MCP Server
MCP_SERVER_URL=http://localhost:7101

# App
API_URL=http://localhost:7102
FRONTEND_URL=http://localhost:7103
```

---

## Key Design Decisions

**Why pgvector over a dedicated vector DB?**
Keeps the stack simple for a learning project. PostgreSQL handles both relational queries (filters by date, bank, card type) and semantic similarity search in a single store. Easier to reason about for learning purposes.

**Why LiteLLM?**
Acts as an abstraction layer — you can swap between Gemini Flash and Claude Haiku without touching agent code. This is a key learning goal: decoupling model choice from agent logic.

**Why Google ADK for orchestration?**
You are building a Retail Deposit Pricing Copilot with ADK. This project reuses those patterns on a simpler domain, reinforcing the same orchestration skills.

**Why two agents instead of one?**
Separation of concerns mirrors real-world multi-agent systems. The Analysis Agent is read-heavy and pattern-oriented; the Subscription Agent is heuristic-based and rule-driven. They share the same data but have distinct goals, making the inter-agent communication boundary visible and learnable.

---

## Success Criteria

- [x] CSV with 50+ rows ingests in < 10 seconds including embedding generation (859 rows tested)
- [x] Semantic search returns relevant transactions for natural language queries
- [ ] Analysis Agent correctly identifies top 5 spending categories
- [ ] Subscription Agent detects at least 3 recurring charges in test data
- [ ] Chat interface returns responses in < 5 seconds (note: LLM inference is 5+ s; streaming mitigates this)
- [x] All MCP tools have typed inputs and outputs
- [x] LiteLLM model swap (Gemini Flash ↔ Claude Haiku) works with zero agent code changes
- [ ] Agent trace panel shows orchestration steps for every chat response (Phase 11)
