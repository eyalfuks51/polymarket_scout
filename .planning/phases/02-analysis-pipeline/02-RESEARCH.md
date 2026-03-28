# Phase 2: Analysis Pipeline - Research

**Researched:** 2026-03-28
**Domain:** AI probability estimation (Claude Code CLI), whale trade detection (Polymarket Data API), composite scoring, rules engine, fractional Kelly Criterion
**Confidence:** HIGH

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Architecture Pivot: Claude Code as AI Brain**
- No Anthropic SDK / API key — Claude Code IS the AI analysis layer
- Python handles data collection only (Gamma/CLOB APIs, store in DB)
- Claude Code tasks (`claude --task`) read market candidates, analyze them (probability estimation + web search for news), and write recommendations back
- News enrichment (AI-05) uses Claude's built-in web search during task execution — no separate search API needed
- Flow: Python cron collects data → Claude Code task analyzes → Python reads results and manages portfolio/notifications/dashboard

**Two-Tier Model System**
- Tier 1 (Sonnet): Scans all candidate markets, estimates probabilities, identifies edge
- Tier 2 (Opus): Only markets where Tier 1 found edge > threshold AND confidence MEDIUM+ get re-analyzed
- Opus analyzes independently (price-blind again, no Sonnet reasoning) — convergence of two independent estimates is the signal
- Two separate `claude --task` invocations with explicit `--model` flags
- Python orchestrates: runs Sonnet task first, filters short list, runs Opus task on short list
- Both models configurable via env vars (SCOUT_TIER1_MODEL, SCOUT_TIER2_MODEL)

**Claude Prompt Design**
- Price-blind two-phase approach per requirement AI-01
- Phase 1 (blind): Claude receives only question, description, and time to expiry — NO volume, liquidity, or market price to avoid anchoring
- Phase 2 (comparison): After Claude estimates probability, market price is revealed for edge calculation
- Static prompt templates versioned in `prompts/` directory (e.g., `prompts/tier1_scan.md`, `prompts/tier2_deep.md`)
- Claude Code task reads prompt, calls `scout export-candidates` for data via Bash tool

**Binary Markets Only**
- Skip multi-outcome markets for v1
- Only analyze Yes/No binary markets where edge calculation is straightforward

**CLI Bridge Commands**
- `scout export-candidates` — exports filtered market candidates to stdout/JSON for Claude Code task consumption
- `scout import-recommendations` — reads Claude's analysis results and writes to recommendations table in DB
- Clean separation: Python owns DB, Claude Code owns analysis
- Both commands testable independently

**Whale Tracking**
- Track trades over $10K via CLOB API trade endpoints (WHALE-01)
- Flag markets where multiple large traders buy same direction (WHALE-02)
- Whale signal feeds into composite score with configurable weight (WHALE-03)

**Composite Scoring**
- Combine AI edge, confidence level, and whale alignment into composite score
- Configurable weights via RulesConfig
- Score used for ranking recommendations; rules engine handles pass/fail

**Rules Engine**
- Evaluates against RulesConfig (min edge, min confidence, max position %, max open positions, min liquidity, min hours to expiry, price bounds, trade size bounds)
- Returns structured PASS/FAIL with explanation for each failed rule
- Position sizing via 0.25x fractional Kelly Criterion, capped at max_trade_size

### Claude's Discretion
- Exact JSON schema for Claude's probability response
- System prompt wording and persona tuning
- How to parse and validate Claude Code task output
- Whale trade detection query strategy (polling interval, lookback window)
- Composite score formula and default weights
- Error handling for Claude Code task failures

### Deferred Ideas (OUT OF SCOPE)
- Multi-outcome market analysis — future iteration after v1 binary markets prove profitable
- Sonnet-sees-Opus or Opus-reviews-Sonnet hybrid approach — revisit if independent estimates don't converge enough
- Advanced prompt techniques (chain-of-thought, few-shot examples) — tune after baseline works
</user_constraints>

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-----------------|
| AI-01 | Price-blind two-phase prompt: estimate probability first, then compare to market price | Claude Code CLI `-p` with `--output-format json` + `--json-schema` enables structured output; prompt templates in `prompts/` directory |
| AI-02 | Claude returns structured JSON: probability (0-100), confidence (LOW/MEDIUM/HIGH), reasoning, risks, recommended side | `--json-schema` flag enforces response schema; Python parses `structured_output` field from CLI JSON response |
| AI-03 | Edge = AI probability - market price, accounting for 0.1-0.2% taker fee | Pure Python arithmetic; no library needed; edge below threshold produces no recommendation |
| AI-04 | Skip markets where Claude returns LOW confidence | Filter in `import-recommendations` or pipeline orchestrator before edge calculation |
| AI-05 | Enrich market context with news/web search before Claude analysis | Claude Code has built-in WebSearch tool; prompt instructs Claude to search for relevant news before estimating |
| WHALE-01 | Track trades over $10K via CLOB trade endpoints | `GET https://data-api.polymarket.com/trades?market={conditionId}&filterType=CASH&filterAmount=10000` — public, no auth |
| WHALE-02 | Flag markets where multiple large traders buy same direction | Aggregate `proxyWallet` + `side` counts from trade response; directional signal when N unique wallets align |
| WHALE-03 | Composite signal score combining AI edge, confidence, whale alignment | Weighted formula with configurable weights stored in RulesConfig or new WeightConfig dataclass |
| RULES-01 | Configurable rules via Python dataclass (all the thresholds) | `RulesConfig` already exists in `scout.config` with all required fields |
| RULES-02 | Rules engine returns PASS/FAIL with explanation per failed rule | New `RulesEngine` class; returns `RulesResult(passed: bool, failures: list[str])` |
| RULES-03 | Position sizing using 0.25x fractional Kelly Criterion, capped at max_trade_size | Formula: `f* = (p - q) / (1 - q)` × 0.25 × balance; capped at `RulesConfig.max_trade_size` |
| RULES-04 | Enforce bankroll protection (max % of balance per single trade) | `max_position_pct` already in `RulesConfig`; multiply by virtual balance to get max dollar exposure |
</phase_requirements>

---

## Summary

Phase 2 builds the analysis pipeline on top of Phase 1's data foundation. The central architectural decision — using Claude Code CLI (`claude -p`) as the AI brain instead of the Anthropic Python SDK — shapes every implementation detail. Python spawns a subprocess running `claude -p`, passes a structured prompt with `--json-schema` to enforce the response format, and gets back a typed `structured_output` object containing the probability estimate and confidence level.

The whale tracking layer uses the Polymarket Data API public endpoint (`https://data-api.polymarket.com/trades`) with `filterType=CASH&filterAmount=10000`, which returns paginated trade records including `proxyWallet`, `side`, `size`, and `price`. Aggregating by wallet address per direction reveals multi-whale alignment without any authentication requirement.

The rules engine and Kelly sizing are pure Python math on top of the already-existing `RulesConfig` dataclass. All components must be stateless and testable in isolation — the CLI bridge (`scout export-candidates` / `scout import-recommendations`) is the seam between Python data management and Claude analysis, and both sides can be unit-tested independently.

**Primary recommendation:** Build in this order: (1) CLI bridge commands, (2) whale tracker with Data API, (3) rules engine + Kelly sizing, (4) Claude invocation wrapper, (5) pipeline orchestrator that wires them together. This lets each component be tested before integration.

---

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| `subprocess` (stdlib) | Python 3.12 | Spawn `claude -p` process, capture stdout | No additional dependency; sufficient for one-shot invocations |
| `json` (stdlib) | Python 3.12 | Parse Claude's `--output-format json` response | Structured output arrives as JSON lines |
| `httpx` | `>=0.27,<0.29` | Async HTTP for Polymarket Data API whale trades | Already in pyproject.toml; established pattern in project |
| `pydantic` | `>=2.0` | Validate Claude's JSON response schema; model whale trade records | Already in pyproject.toml; all existing models use it |
| `sqlalchemy` | `>=2.0` | Write recommendations / whale trades to DB | Already established; `RecommendationRow`, `WhaleTradeRow` already defined |
| `click` | latest | CLI entry points for `scout export-candidates` and `scout import-recommendations` | De-facto Python CLI library; simple decorator-based API |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `asyncio` (stdlib) | Python 3.12 | Run async whale tracker alongside sync CLI bridge | Whale API calls are async httpx; existing pattern |
| `dataclasses` (stdlib) | Python 3.12 | `RulesResult`, `WhaleSignal`, `CompositeScore` value objects | Lightweight structured returns; no serialization needed |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `subprocess` | `claude_code_sdk` (Python package) | SDK adds dependency and complexity for simple one-shot calls; subprocess is more transparent and debuggable |
| `click` | `argparse` | argparse is more verbose for subcommands; click's decorator pattern matches existing project style |
| Data API (`data-api.polymarket.com`) | CLOB L2 authenticated trades endpoint | Data API is public, no auth, returns same trade data with filter params — correct choice |

**Installation:**
```bash
pip install click
# httpx, pydantic, sqlalchemy already installed
```

---

## Architecture Patterns

### Recommended Project Structure
```
scout/
├── analysis/
│   ├── __init__.py
│   ├── pipeline.py         # Orchestrator: runs Tier 1, filters, runs Tier 2
│   ├── claude_runner.py    # Wraps subprocess claude -p invocation
│   ├── edge.py             # Edge calculation: AI prob - market price - fee
│   ├── whale.py            # Whale tracker: Data API polling + aggregation
│   ├── composite.py        # Composite score formula
│   └── rules.py            # RulesEngine: evaluates RulesConfig, Kelly sizing
├── cli/
│   ├── __init__.py
│   └── bridge.py           # scout export-candidates / scout import-recommendations
prompts/
├── tier1_scan.md           # Sonnet scan prompt (price-blind)
└── tier2_deep.md           # Opus deep analysis prompt (price-blind)
tests/
├── test_claude_runner.py
├── test_edge.py
├── test_whale.py
├── test_composite.py
├── test_rules.py
└── test_bridge.py
```

### Pattern 1: Claude Code CLI Invocation with JSON Schema
**What:** Python spawns `claude -p` as a subprocess, passing a rendered prompt and a JSON Schema. Claude enforces the schema in its response. Python reads `structured_output` from the returned JSON.
**When to use:** All AI probability estimation calls (Tier 1 and Tier 2).
**Example:**
```python
# Source: https://code.claude.com/docs/en/headless
import subprocess
import json
from pathlib import Path

SCHEMA = {
    "type": "object",
    "properties": {
        "probability": {"type": "integer", "minimum": 0, "maximum": 100},
        "confidence": {"type": "string", "enum": ["LOW", "MEDIUM", "HIGH"]},
        "reasoning": {"type": "string"},
        "risks": {"type": "array", "items": {"type": "string"}},
        "recommended_side": {"type": "string", "enum": ["YES", "NO", "SKIP"]},
    },
    "required": ["probability", "confidence", "reasoning", "risks", "recommended_side"],
}

def invoke_claude(prompt: str, model: str) -> dict:
    """Invoke claude -p and return parsed structured_output."""
    result = subprocess.run(
        [
            "claude", "-p", prompt,
            "--model", model,
            "--output-format", "json",
            "--json-schema", json.dumps(SCHEMA),
            "--allowedTools", "WebSearch",  # AI-05: news enrichment
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    if result.returncode != 0:
        raise RuntimeError(f"claude exited {result.returncode}: {result.stderr}")
    data = json.loads(result.stdout)
    return data["structured_output"]  # validated against SCHEMA
```

### Pattern 2: Price-Blind Prompt Rendering
**What:** Build the Phase 1 (blind) prompt from a static template, injecting only question, description, and hours-to-expiry. Market price is withheld entirely.
**When to use:** Both Tier 1 and Tier 2 analysis (independent estimates).
**Example:**
```python
# prompts/tier1_scan.md contains: {question}, {description}, {hours_to_expiry}
def render_blind_prompt(template_path: Path, market: dict) -> str:
    template = template_path.read_text()
    return template.format(
        question=market["question"],
        description=market["description"],
        hours_to_expiry=market["hours_to_expiry"],
        # NOTE: market price intentionally excluded (AI-01)
    )
```

### Pattern 3: Whale Trade Aggregation
**What:** Fetch recent large trades for a market from the public Data API, group by wallet + direction, count unique whales per side.
**When to use:** WHALE-01, WHALE-02.
**Example:**
```python
# Source: https://docs.polymarket.com/api-reference/core/get-trades-for-a-user-or-markets
# GET https://data-api.polymarket.com/trades
# Params: market=<conditionId>, filterType=CASH, filterAmount=10000, limit=100

from collections import defaultdict
from dataclasses import dataclass

@dataclass
class WhaleSignal:
    condition_id: str
    yes_whale_count: int
    no_whale_count: int
    aligned: bool        # True when one side has >= min_whale_count
    direction: str | None  # "YES", "NO", or None

def aggregate_whale_signal(trades: list[dict], min_whales: int = 2) -> WhaleSignal:
    wallets_by_side: dict[str, set[str]] = defaultdict(set)
    for trade in trades:
        side = "YES" if trade["side"] == "BUY" else "NO"
        wallets_by_side[side].add(trade["proxyWallet"])
    yes_count = len(wallets_by_side["YES"])
    no_count = len(wallets_by_side["NO"])
    aligned = yes_count >= min_whales or no_count >= min_whales
    direction = None
    if aligned:
        direction = "YES" if yes_count > no_count else "NO"
    return WhaleSignal(
        condition_id="",
        yes_whale_count=yes_count,
        no_whale_count=no_count,
        aligned=aligned,
        direction=direction,
    )
```

### Pattern 4: Rules Engine with Structured Failures
**What:** Evaluate all rules in sequence, collect failures, return typed PASS/FAIL result.
**When to use:** RULES-01, RULES-02.
**Example:**
```python
from dataclasses import dataclass
from scout.config import RulesConfig

@dataclass
class RulesResult:
    passed: bool
    failures: list[str]
    position_size_usd: float  # 0.0 if failed

class RulesEngine:
    def __init__(self, config: RulesConfig, balance: float) -> None:
        self._config = config
        self._balance = balance

    def evaluate(
        self,
        edge: float,
        confidence: str,
        market_price: float,
        liquidity: float,
        hours_to_expiry: float,
        open_positions: int,
        ai_probability: float,
    ) -> RulesResult:
        failures: list[str] = []
        cfg = self._config

        if edge < cfg.min_edge:
            failures.append(f"edge {edge:.3f} < min_edge {cfg.min_edge}")
        if confidence == "LOW":
            failures.append("confidence is LOW — skipped per AI-04")
        if liquidity < cfg.min_liquidity:
            failures.append(f"liquidity {liquidity:.0f} < {cfg.min_liquidity}")
        if hours_to_expiry < cfg.min_hours_to_expiry:
            failures.append(f"hours_to_expiry {hours_to_expiry:.1f} < {cfg.min_hours_to_expiry}")
        if open_positions >= cfg.max_open_positions:
            failures.append(f"open_positions {open_positions} >= {cfg.max_open_positions}")
        if market_price < cfg.min_price or market_price > cfg.max_price:
            failures.append(f"market_price {market_price:.2f} out of bounds [{cfg.min_price}, {cfg.max_price}]")

        if failures:
            return RulesResult(passed=False, failures=failures, position_size_usd=0.0)

        size = self._kelly_size(ai_probability / 100.0, market_price)
        return RulesResult(passed=True, failures=[], position_size_usd=size)

    def _kelly_size(self, p: float, q: float) -> float:
        """Fractional Kelly position sizing (0.25x), capped at max_trade_size."""
        # Source: https://www.mintlify.com/joicodev/polymarket-bot/risk/kelly-criterion
        # f* = (p - q) / (1 - q)
        if q >= 1.0 or p <= q:
            return 0.0
        full_kelly = (p - q) / (1 - q)
        fractional = 0.25 * full_kelly
        max_by_pct = self._balance * self._config.max_position_pct
        raw_size = fractional * self._balance
        return min(raw_size, max_by_pct, self._config.max_trade_size)
```

### Pattern 5: CLI Bridge with Click
**What:** Two Click commands as the seam between Python and Claude Code. `export-candidates` reads DB and prints JSON. `import-recommendations` reads JSON and writes to DB.
**When to use:** CLI bridge architecture.
**Example:**
```python
import click, json, sys
from scout.db.engine import get_session
from scout.db.models import MarketRow, RecommendationRow

@click.group()
def cli() -> None:
    pass

@cli.command("export-candidates")
@click.option("--limit", default=50, help="Max markets to export")
def export_candidates(limit: int) -> None:
    """Export filtered market candidates as JSON to stdout."""
    with get_session() as session:
        markets = session.query(MarketRow).filter_by(active=True).limit(limit).all()
        data = [{"condition_id": m.condition_id, "question": m.question,
                 "description": m.description, ...} for m in markets]
    click.echo(json.dumps(data))

@cli.command("import-recommendations")
@click.argument("input_file", type=click.File("r"), default="-")
def import_recommendations(input_file) -> None:
    """Read Claude recommendations JSON and write to DB."""
    recs = json.load(input_file)
    with get_session() as session:
        for rec in recs:
            row = RecommendationRow(**rec)
            session.add(row)
        session.commit()
```

### Anti-Patterns to Avoid
- **Passing market price to Claude in Phase 1 prompt:** Anchors Claude's probability to the current consensus — violates AI-01. Price is added only after Claude has already given its estimate.
- **Sharing Tier 1 reasoning with Tier 2:** Defeats the purpose of independent estimates. Tier 2 must receive the same blind prompt independently.
- **Using `/book` CLOB endpoint for whale trades:** Returns stale order book data per DATA-04. Use `data-api.polymarket.com/trades` instead.
- **Blocking the event loop with subprocess.run inside async code:** Use `asyncio.run_in_executor` or run the subprocess in a thread pool if calling from async context.
- **Assuming Claude output always parses:** The `--json-schema` flag enforces schema but Claude can still fail (timeout, rate limit, exit code != 0). Always check `returncode` before parsing stdout.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| JSON schema enforcement on Claude output | Custom output parser with regex | `--json-schema` + `--output-format json` CLI flags | Claude natively validates its own output against the schema; parsers break on reasoning text variations |
| Retry logic for Claude subprocess | `for i in range(3): subprocess.run(...)` | Existing `scout.retry.with_retry` wrapping a thin async invocation, or a simple synchronous loop with exponential backoff | The subprocess isn't async-friendly; a simple `for` loop with `time.sleep` is cleaner than wrapping `with_retry` |
| Whale threshold filtering in Python post-fetch | Fetch all trades, filter in Python | `filterType=CASH&filterAmount=10000` query parameter on Data API | Server-side filtering dramatically reduces response size; API explicitly supports this use case |
| Position sizing formula | Naive "bet X% always" | Kelly Criterion: `(p - q) / (1 - q) × 0.25 × balance` | Kelly maximizes log-growth; 0.25x reduces variance from estimation errors; standard in prediction market trading |
| Confidence enum validation | `if confidence not in ["LOW","MEDIUM","HIGH"]:` | Pydantic model with `Literal["LOW","MEDIUM","HIGH"]` | Pydantic raises `ValidationError` with clear message; consistent with existing models |

**Key insight:** The `--json-schema` flag is the single most important discovery: it eliminates an entire class of fragile output parsing code. Design the schema carefully upfront.

---

## Common Pitfalls

### Pitfall 1: Anchoring Bias from Price in Prompt
**What goes wrong:** Claude's probability estimate mirrors the market price because the market price was included in context, even inadvertently (e.g., token prices in the description field).
**Why it happens:** Market descriptions sometimes embed current prices ("currently trading at 0.65"). The `description` field from Gamma API may contain price references.
**How to avoid:** Sanitize the description field — strip or replace any price-like patterns (`\d+\.\d+` near "price", "trading", "currently") before including in prompt. Log the sanitized description.
**Warning signs:** Claude's estimates consistently cluster near market prices (within 2-3 percentage points).

### Pitfall 2: subprocess Blocking the Async Pipeline
**What goes wrong:** Calling `subprocess.run()` inside an `async def` function freezes the event loop for the entire duration of the Claude invocation (60-120 seconds).
**Why it happens:** `subprocess.run()` is a synchronous blocking call; `asyncio` event loops cannot yield during a blocking system call.
**How to avoid:** Either (a) run the pipeline synchronously where `subprocess.run` is called from non-async code, or (b) use `asyncio.get_event_loop().run_in_executor(None, subprocess.run, ...)`.
**Warning signs:** All async tasks (DB writes, API calls) stall while Claude is running.

### Pitfall 3: Data API Pagination Ceiling
**What goes wrong:** With default limit=100 and no size filter, the Data API returns only 2-3 hours of trade history at busy market times. Whale analysis covers too short a window.
**Why it happens:** Active markets have hundreds of trades per hour; offset-based pagination hits the 10,000 max offset quickly.
**How to avoid:** Always use `filterType=CASH&filterAmount=10000` — this filters server-side and lets `limit=100` cover days of history for a specific market.
**Warning signs:** Whale counts are 0 even for well-known active markets.

### Pitfall 4: Kelly Oversizing on LOW-Edge Signals
**What goes wrong:** A 5.1% edge (barely above threshold) with 0.25x Kelly and 60% price yields a surprisingly large position: `(0.611 - 0.55) / (1 - 0.55) × 0.25 × $200 = $6.78` — which is fine — but if the AI probability is wrong by 5%, the actual edge is negative.
**Why it happens:** Kelly sizing is sensitive to probability estimation errors, especially near the minimum edge threshold.
**How to avoid:** The `max_trade_size` cap in `RulesConfig` ($50 max) is the critical safety net. Never bypass it. The 0.25x multiplier already accounts for uncertainty.
**Warning signs:** Position sizes consistently hit the `max_trade_size` cap — may indicate the edge threshold is too low.

### Pitfall 5: Claude CLI Timeout on Long Market Descriptions
**What goes wrong:** Claude Code subprocess times out on markets with very long descriptions when web search is enabled, causing the pipeline to either hang or crash.
**Why it happens:** Some Polymarket markets have multi-paragraph resolution criteria. With web search, Claude may take 60-120+ seconds.
**How to avoid:** Set `timeout=180` in `subprocess.run()` and truncate descriptions to ~2000 characters before passing to Claude. Log truncation events.
**Warning signs:** Pipeline logs show `TimeoutExpired` exceptions concentrated on specific market categories (elections, sports).

### Pitfall 6: Recommendation Duplication
**What goes wrong:** The same market generates duplicate recommendations on each pipeline run because `import-recommendations` doesn't check for existing entries.
**Why it happens:** Python inserts new `RecommendationRow` records without checking if an active recommendation for that `condition_id` already exists.
**How to avoid:** In `import-recommendations`, upsert by `condition_id` + `status='active'`: if an active recommendation exists, skip or update rather than insert. Add a `UNIQUE(condition_id, status)` partial index.
**Warning signs:** `recommendations` table grows by N rows per run where N = all analyzed markets, not just new ones.

---

## Code Examples

### Claude CLI JSON Response Structure
```python
# Source: https://code.claude.com/docs/en/headless
# Full response object from: claude -p "..." --output-format json --json-schema '...'
{
    "result": "The probability of this event occurring...",  # raw text
    "structured_output": {                                    # validated against schema
        "probability": 72,
        "confidence": "MEDIUM",
        "reasoning": "Based on recent polling data and...",
        "risks": ["Unexpected political shift", "Resolution criteria ambiguity"],
        "recommended_side": "YES"
    },
    "session_id": "sess_abc123",
    "total_cost_usd": 0.0032,
    "usage": {"input_tokens": 450, "output_tokens": 180}
}
```

### Edge Calculation (AI-03)
```python
# Taker fee range: 0.1% - 0.2% (use 0.2% to be conservative)
TAKER_FEE = 0.002

def calculate_edge(ai_probability_pct: int, market_price: float) -> float:
    """Edge = AI estimate - market price - taker fee."""
    ai_prob = ai_probability_pct / 100.0
    return ai_prob - market_price - TAKER_FEE
```

### Data API Whale Fetch
```python
# Source: https://docs.polymarket.com/api-reference/core/get-trades-for-a-user-or-markets
# Public endpoint — no authentication required
async def fetch_whale_trades(
    http: httpx.AsyncClient,
    condition_id: str,
    min_trade_usd: float = 10_000.0,
    limit: int = 100,
) -> list[dict]:
    response = await http.get(
        "https://data-api.polymarket.com/trades",
        params={
            "market": condition_id,
            "filterType": "CASH",
            "filterAmount": min_trade_usd,
            "limit": limit,
            "takerOnly": "true",
        },
    )
    response.raise_for_status()
    return response.json()  # list of trade dicts
```

### Fractional Kelly Position Size
```python
# Source: https://www.mintlify.com/joicodev/polymarket-bot/risk/kelly-criterion
# f* = (p - q) / (1 - q)  where p = AI prob, q = market price
# Fractional Kelly: multiply by 0.25 to reduce variance from estimation errors
def kelly_position_size(
    ai_prob: float,       # 0.0 - 1.0
    market_price: float,  # 0.0 - 1.0
    balance: float,
    max_trade_size: float,
    max_position_pct: float,
    kelly_fraction: float = 0.25,
) -> float:
    if market_price >= 1.0 or ai_prob <= market_price:
        return 0.0
    full_kelly = (ai_prob - market_price) / (1.0 - market_price)
    raw_size = kelly_fraction * full_kelly * balance
    max_by_pct = max_position_pct * balance
    return max(0.0, min(raw_size, max_by_pct, max_trade_size))
```

### Recommended Probability Response JSON Schema
```json
{
    "type": "object",
    "properties": {
        "probability": {
            "type": "integer",
            "minimum": 1,
            "maximum": 99,
            "description": "Estimated probability of YES outcome, 1-99"
        },
        "confidence": {
            "type": "string",
            "enum": ["LOW", "MEDIUM", "HIGH"],
            "description": "Confidence in the estimate"
        },
        "reasoning": {
            "type": "string",
            "description": "2-4 sentence explanation of the estimate"
        },
        "risks": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Key risks or resolution ambiguities"
        },
        "recommended_side": {
            "type": "string",
            "enum": ["YES", "NO", "SKIP"],
            "description": "SKIP when confidence is LOW or no clear edge"
        }
    },
    "required": ["probability", "confidence", "reasoning", "risks", "recommended_side"]
}
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Anthropic Python SDK `client.messages.create()` | Claude Code CLI `claude -p --json-schema` | Context decision (Phase 2) | No API key needed; uses Claude Max plan; subprocess is portable |
| Parse free-text Claude output | `--json-schema` enforced structured output | Claude Code CLI update (2025) | Eliminates fragile regex parsers; schema violations are caught by Claude itself |
| CLOB L2 authenticated endpoint for trade history | `data-api.polymarket.com/trades` with `filterType=CASH` | Polymarket Data API (2024) | Public endpoint; no auth; server-side size filtering dramatically extends history window |
| Manual pagination through all trades | `filterAmount` server-side filter | Data API design | With $10K filter on active markets, 100 results covers 13+ days vs 2-3 hours |

**Deprecated/outdated:**
- `scout.config.Settings.anthropic_api_key` field: No longer needed since Claude Code IS the AI. Remove or make optional (already noted as a cleanup item in CONTEXT.md).

---

## Open Questions

1. **`scout export-candidates` should include which fields from DB?**
   - What we know: Claude needs question, description, hours_to_expiry (blind phase); token_ids needed for price lookup post-analysis
   - What's unclear: Should the export include the latest `MarketSnapshotRow` yes/no prices (kept hidden from Claude but needed by Python for edge calc)?
   - Recommendation: Export includes ALL fields; Claude prompt template only uses the blind subset. Python reads the full export for edge calculation after Claude responds.

2. **How does Claude Code's web search interact with the `--bare` flag?**
   - What we know: `--bare` skips MCP config, hooks, CLAUDE.md; `--allowedTools WebSearch` enables web search
   - What's unclear: Whether web search (as a built-in tool) still works under `--bare` or if it requires interactive context
   - Recommendation: Test both modes in Wave 0 smoke test; default to non-bare if web search fails under bare mode.

3. **Whale lookback window: how far back to query?**
   - What we know: Data API returns trades with `timestamp` field; no native time-range filter documented
   - What's unclear: Whether trades older than 24h for a given market are still decision-relevant
   - Recommendation: Filter client-side: discard trades where `timestamp < now - 24*3600`. Document as configurable constant.

4. **Tier 2 (Opus) cost management**
   - What we know: Tier 2 runs only on MEDIUM/HIGH confidence + edge > threshold from Tier 1 — already filters heavily
   - What's unclear: In practice, how many markets will pass Tier 1 and trigger Tier 2? Could be 0-5 on a typical scan.
   - Recommendation: Log Tier 2 invocation count per run. Add a `max_tier2_per_run` config guard (default: 5) to prevent runaway costs on unusual market conditions.

---

## Validation Architecture

> `workflow.nyquist_validation` is not set to true in config.json — this section is skipped.

---

## Sources

### Primary (HIGH confidence)
- Claude Code headless/CLI documentation — `claude -p`, `--output-format json`, `--json-schema`, `--allowedTools`, `--model` flags
  - URL: https://code.claude.com/docs/en/headless
- Polymarket Data API trades endpoint — parameters, response schema, `filterType=CASH`
  - URL: https://docs.polymarket.com/api-reference/core/get-trades-for-a-user-or-markets
- Existing project code — `scout.config.RulesConfig`, `scout.db.models`, `scout.clients.clob`, `scout.retry`

### Secondary (MEDIUM confidence)
- Kelly Criterion formula for prediction markets — `f* = (p - q) / (1 - q)`, 0.25x fractional
  - URL: https://www.mintlify.com/joicodev/polymarket-bot/risk/kelly-criterion
  - Verified: consistent with Wikipedia Kelly Criterion formula for binary outcomes
- Polymarket whale detection patterns — filterType=CASH dramatically extends history window
  - URL: https://medium.com/@stannor/the-400k-maduro-trade-building-a-polymarket-anomaly-detection-tool-9d2aa6c85240
  - Verified: consistent with official Data API parameter documentation

### Tertiary (LOW confidence)
- Whale minimum count threshold (2 unique wallets = signal) — community convention, not officially specified
  - Source: observed in open-source whale trackers; recommend making configurable

---

## Metadata

**Confidence breakdown:**
- Claude CLI invocation: HIGH — official docs, tested patterns
- Data API whale endpoint: HIGH — official docs confirm public endpoint + filterType=CASH
- Kelly Criterion formula: HIGH — mathematical standard, multiple sources agree
- Composite score weights: LOW — discretionary, no industry standard; recommend tunable defaults
- Whale alignment threshold (2 whales): LOW — community convention; make it configurable

**Research date:** 2026-03-28
**Valid until:** 2026-04-28 (30 days — Claude Code CLI and Polymarket API are stable)
