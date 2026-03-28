# Stack Research

**Domain:** Prediction market analysis + paper trading system (Python backend, React frontend)
**Researched:** 2026-03-28
**Confidence:** HIGH (all versions verified against PyPI/npm as of research date)

## Recommended Stack

### Core Technologies

| Technology | Version | Purpose | Why Recommended |
|------------|---------|---------|-----------------|
| Python | 3.12+ | Backend runtime | Official Polymarket SDKs target Python; 3.12 brings performance improvements and better error messages. Avoid 3.13 until library ecosystem catches up. |
| py-clob-client | 0.34.6 | Polymarket CLOB API — order books, prices, trades (whale data) | Official Polymarket Python SDK. Read endpoints are public (no auth needed for Phase 1). Actively maintained (last release Feb 2026). |
| httpx | >=0.27,<0.29 | HTTP client for Gamma API (and general API calls) | The official Polymarket agents repo uses httpx. Supports both sync and async. Fully type-annotated. Required by python-telegram-bot as a hard dependency. |
| anthropic | 0.86.0 | Claude AI probability estimation | Project constraint: Claude API only. Latest SDK as of Mar 2026. Supports structured outputs via tool use for reliable JSON responses from LLM. |
| FastAPI | 0.135.2 | Backend REST API serving dashboard data | Project constraint. Async-native, auto-generates OpenAPI docs, Pydantic integration is first-class. Actively maintained. |
| SQLAlchemy | 2.0.48 | ORM for SQLite persistence | Project constraint. Version 2.0 API is the current standard — use mapped_column() not Column(). Avoid 2.1 (beta) until stable. |
| pydantic | 2.12.x | Data validation and market/trade models | FastAPI depends on it; use v2 API exclusively (BaseModel with model_validator, not validator). Pydantic v1 compatibility shims slow everything down. |
| pydantic-settings | 2.13.1 | Config management via .env file | Replaces python-dotenv for typed config. Reads from .env automatically, supports field_validator, perfect for ANTHROPIC_API_KEY, TELEGRAM_BOT_TOKEN, risk params. |
| python-telegram-bot | 22.7 | Telegram notifications and daily digest | Project constraint. v20+ uses async natively; v22.7 is current stable. Use Bot.send_message() directly (no Updater needed for send-only). Requires Python >=3.10. |
| APScheduler | 3.11.2 | Daily automated scan scheduling | BackgroundScheduler runs in a thread alongside FastAPI. Cron triggers for daily digest. Simpler than Celery for a single-machine personal tool. |
| React | 19.2.4 | Dashboard UI | Project constraint. v19 stable since Dec 2024, latest is 19.2.4. Server Components not needed here — standard SPA is correct. |
| Vite | 8.x | Frontend build tool | Project constraint. v8 uses Rolldown for 10-30x faster builds. Standard for React + Tailwind in 2026. |
| Tailwind CSS | 4.x | Dashboard styling | Project constraint. v4 changed setup completely — uses @tailwindcss/vite plugin, no tailwind.config.js needed. |
| Recharts | 3.8.1 | Performance charts and P&L visualization | Project constraint. Composable, React-native charting. AreaChart for P&L over time, BarChart for edge scores. Works cleanly with Tailwind. |

### Supporting Libraries

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| uvicorn | >=0.30 | ASGI server for FastAPI | Always — FastAPI requires an ASGI server. Use uvicorn[standard] for watchfiles-based reload in dev. |
| python-dotenv | 2.x | Load .env in CLI scripts | For standalone CLI scripts that don't use the full FastAPI app context. pydantic-settings already handles .env for the app. |
| tenacity | 8.x | Retry logic with exponential backoff | Wrap all Polymarket API calls and Claude API calls. Use @retry(wait=wait_exponential, stop=stop_after_attempt(3)). Do NOT write manual retry loops. |
| structlog or logging | stdlib | Structured application logging | Project constraint specifies Python logging module. Use logging.getLogger(__name__) in every module with a common formatter configured at app startup. |
| pytest | 8.x | Test framework | Unit tests for rules engine, Kelly Criterion calculations, and P&L math — pure functions that need correctness guarantees before paper trading. |
| pytest-asyncio | 0.23.x | Async test support | Required for testing async FastAPI endpoints and any async service functions. |

### Development Tools

| Tool | Purpose | Notes |
|------|---------|-------|
| uv | Python package manager and venv | Dramatically faster than pip. Use `uv sync` with pyproject.toml. Replaces pip + virtualenv combo on Windows. |
| pyproject.toml | Project metadata and dependency pinning | Modern standard. Declare dependencies with version ranges here; use uv.lock for reproducible installs. |
| pathlib.Path | All file path operations | Project constraint. Never use string paths or os.path on Windows — pathlib handles separators correctly. |
| npm / node | Frontend package management | Standard; use `npm create vite@latest` to scaffold frontend. |

## Installation

```bash
# Python backend (using uv)
uv init polymarket-scout
uv add fastapi[standard] uvicorn[standard]
uv add sqlalchemy pydantic pydantic-settings
uv add py-clob-client httpx
uv add anthropic
uv add python-telegram-bot
uv add apscheduler tenacity
uv add python-dotenv

# Dev/test dependencies
uv add --dev pytest pytest-asyncio

# Frontend (from project root)
npm create vite@latest frontend -- --template react-ts
cd frontend
npm install
npm install recharts
npm install -D tailwindcss @tailwindcss/vite
```

## Alternatives Considered

| Recommended | Alternative | When to Use Alternative |
|-------------|-------------|-------------------------|
| py-clob-client (official) | aiopolymarket | If you need fully async CLOB client; aiopolymarket is async-native but less battle-tested than the official SDK |
| py-clob-client + httpx for Gamma | polymarket-apis (PyPI) | polymarket-apis wraps both APIs with Pydantic validation; useful for teams but adds abstraction that makes debugging harder for a solo project |
| APScheduler | Celery + Redis | Only if you need distributed task queues across multiple workers — massively over-engineered for a single-machine personal tool |
| APScheduler | schedule (stdlib-style) | schedule is simpler but lacks cron syntax and misses jobs if the process is sleeping |
| SQLAlchemy 2.0 ORM | raw sqlite3 module | Use raw sqlite3 only for quick one-off migration scripts — ORM gives you type safety and future portability |
| pydantic-settings | python-dotenv alone | python-dotenv loads strings only; pydantic-settings gives you typed config with validation (int risk params, Decimal balances) |
| python-telegram-bot | Telegram httpx calls | Direct HTTP calls work but you lose rate limiting, retry handling, and the clean send_message API |
| Recharts | Chart.js / Plotly | Recharts is React-native (no useEffect wiring needed). Chart.js requires imperative canvas management. Plotly is too heavy for a simple P&L line chart. |
| Vite 8 | Create React App | CRA is unmaintained since 2023. Vite 8 is the unambiguous standard. |
| Tailwind v4 | Tailwind v3 | v3 works but v4 setup is simpler with Vite (one plugin, no config file). Don't start new projects on v3. |

## What NOT to Use

| Avoid | Why | Use Instead |
|-------|-----|-------------|
| requests (sync) | Blocks the event loop inside FastAPI async endpoints; also not used by official Polymarket repos | httpx (supports both sync and async, same API) |
| aiohttp | More complex API than httpx for mixed sync/async needs; no sync mode | httpx |
| OpenAI SDK | Project constraint: Claude API only | anthropic SDK |
| PostgreSQL | Zero benefit over SQLite for a single-user tool — adds a running service process on Windows with no upside | SQLite via SQLAlchemy |
| Celery | Distributed task queue requiring Redis/RabbitMQ broker; massive operational overhead for scheduling one daily job | APScheduler BackgroundScheduler |
| SQLAlchemy 2.1 (beta) | Beta as of Jan 2026; API changes from 2.0 could break things mid-project | SQLAlchemy 2.0.48 (stable) |
| python-telegram-bot v13 or below | Pre-async architecture; v20+ broke the API intentionally. All docs you find from pre-2022 are wrong. | python-telegram-bot 22.x |
| Pydantic v1 compatibility layer | `from pydantic.v1 import ...` is a migration shim — using it means writing throwaway code | Native pydantic v2 API from the start |
| ChromaDB / vector stores | The Polymarket agents repo uses Chroma for news retrieval — overkill for this project which uses Claude directly without RAG | Direct Claude API calls with market data in the prompt |

## Stack Patterns by Variant

**For the Gamma API (market scanning):**
- Use httpx directly with a thin GammaClient class (modeled after the official agents/polymarket/gamma.py)
- Paginate with `limit` and `offset` query params
- Return typed Pydantic models, not raw dicts

**For the CLOB API (whale/order book data):**
- Use py-clob-client's public read methods (get_order_book, get_trades)
- No L1/L2 auth needed for Phase 1 (read-only)
- Only add wallet key setup when Phase 2 live trading begins

**For Claude AI analysis:**
- Use tool_use (structured outputs) to get back typed JSON probability estimates — never parse free-form text
- Define a fixed Pydantic schema for the response (probability, confidence, reasoning)
- Batch market context in a single prompt where possible to reduce API calls

**For FastAPI + SQLAlchemy:**
- Use async SQLAlchemy sessions (AsyncSession) with asyncpg-style sqlite+aiosqlite if you want full async
- OR use sync sessions in a threadpool (run_in_executor) — simpler for SQLite
- For a personal tool, sync SQLAlchemy sessions are fine; SQLite has no connection pool benefits to gain from async

**For Windows compatibility:**
- Use pathlib.Path everywhere — never hardcode separators
- APScheduler works fine on Windows (no fork issues like on Linux)
- Run uvicorn dev server with `uvicorn app.main:app --reload` — works identically on Windows/Unix

## Version Compatibility

| Package | Compatible With | Notes |
|---------|-----------------|-------|
| python-telegram-bot 22.x | httpx >=0.27,<0.29 | PTB pins httpx; match this range for all httpx usage in the project to avoid conflicts |
| pydantic-settings 2.13.x | pydantic 2.x | pydantic-settings 2.x requires pydantic 2.x — they must be in sync |
| FastAPI 0.135.x | pydantic 2.x | FastAPI 0.100+ dropped pydantic v1 support; v2 only |
| SQLAlchemy 2.0.x | Python 3.12 | Fully compatible; mapped_column() is the 2.0 API standard |
| APScheduler 3.x | Python 3.12 | APScheduler 4.x (alpha) has a completely redesigned API — stay on 3.x stable |
| Tailwind CSS 4.x | Vite 8.x | Requires @tailwindcss/vite plugin (not postcss config). No tailwind.config.js. |
| Recharts 3.x | React 19.x | Recharts 3 supports React 18+; confirmed compatible with React 19 |

## Sources

- [py-clob-client GitHub releases](https://github.com/Polymarket/py-clob-client/releases) — v0.34.6 confirmed, Feb 2026
- [anthropic PyPI](https://pypi.org/project/anthropic/) — v0.86.0 confirmed, Mar 18, 2026
- [python-telegram-bot PyPI](https://pypi.org/project/python-telegram-bot/) — v22.7 confirmed, Mar 16, 2026
- [FastAPI PyPI](https://pypi.org/project/fastapi/) — v0.135.2 confirmed
- [SQLAlchemy GitHub releases](https://github.com/sqlalchemy/sqlalchemy/releases) — v2.0.48 stable, v2.1.0b1 beta (avoid)
- [pydantic-settings PyPI](https://pypi.org/project/pydantic-settings/) — v2.13.1, Feb 19, 2026
- [APScheduler PyPI](https://pypi.org/project/APScheduler/) — v3.11.2 stable
- [React npm](https://www.npmjs.com/package/react) — v19.2.4 (Jan 26, 2026)
- [Vite releases](https://vite.dev/releases) — v8.0.3 (uses Rolldown)
- [Recharts npm](https://www.npmjs.com/package/recharts) — v3.8.1
- [Polymarket/agents gamma.py](https://github.com/Polymarket/agents/blob/main/agents/polymarket/gamma.py) — confirms httpx usage for Gamma API
- [Polymarket CLOB docs](https://docs.polymarket.com/developers/CLOB/clients/methods-overview) — confirms read endpoint availability without auth

---
*Stack research for: Polymarket prediction market analysis and paper trading system*
*Researched: 2026-03-28*
