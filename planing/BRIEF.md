# Polymarket Smart Scout — Claude Code Prompt

## הנחיות כלליות לקלוד קוד

אתה בונה כלי בשם **Polymarket Smart Scout** — מערכת מחקר, המלצות, ו-paper trading ל-Polymarket.
המטרה: לעזור למשתמש מתחיל לגלות הזדמנויות רווחיות ב-Polymarket, לבדוק אותן ב-paper trading, ורק אחרי הוכחה מספרית לעבור לטריידים אמיתיים.

**חשוב: המשתמש עובד על Windows עם Claude Code. כל ההוראות צריכות לעבוד ב-Windows (PowerShell / cmd).**

---

## 🏗️ Stack טכנולוגי (בחירה מנומקת)

### Backend: **Python 3.12+**
**למה Python ולא Node.js/TypeScript:**
- הריפו הרשמי `Polymarket/agents` כתוב ב-Python — זו ההשקעה הגדולה ביותר של Polymarket בתמיכה למפתחים
- `py-clob-client` הוא הקליינט הרשמי הבשל ביותר עם הכי הרבה דוגמאות ותיעוד
- ספריות data science (pandas, numpy) שקריטיות לניתוח וסטטיסטיקות
- האקוסיסטם של AI/LLM (langchain, openai SDK) חזק יותר ב-Python

### Frontend Dashboard: **React + Vite + Tailwind + Recharts**
- דשבורד localhost ויזואלי לצפייה בהמלצות, P&L, היסטוריה
- Stack מוכר למשתמש (React + Vite + Tailwind)

### Database: **SQLite** (via SQLAlchemy)
- אפס תלויות חיצוניות, קובץ אחד, מושלם ל-MVP על Windows
- מאוחר יותר אפשר לשדרג ל-PostgreSQL אם צריך

### התראות: **Telegram Bot** (python-telegram-bot)
- התראות בזמן אמת על המלצות חדשות
- סיכום יומי של ביצועי ה-paper portfolio

### AI Layer: **Claude API** (via anthropic SDK)
- ניתוח שווקים וחישוב הסתברויות
- השוואה בין הערכת AI לבין מחיר השוק (edge detection)

---

## 📁 מבנה הפרויקט

```
C:\dev\github\personal\polymarket-scout\
├── .env                          # מפתחות API (לא ב-git!)
├── .env.example                  # תבנית
├── .gitignore
├── requirements.txt
├── README.md
│
├── scout/                        # Backend Python package
│   ├── __init__.py
│   ├── config.py                 # טעינת env vars + קונפיגורציה
│   │
│   ├── data/                     # שכבת Data
│   │   ├── __init__.py
│   │   ├── gamma_client.py       # Wrapper ל-Gamma API (שווקים, אירועים, מחירים)
│   │   ├── clob_client.py        # Wrapper ל-CLOB API (order book, liquidity)
│   │   ├── models.py             # SQLAlchemy models (markets, recommendations, paper_trades, snapshots)
│   │   └── db.py                 # Database setup + session management
│   │
│   ├── analysis/                 # שכבת ניתוח
│   │   ├── __init__.py
│   │   ├── market_scanner.py     # סריקה ואיתור שווקים מעניינים
│   │   ├── edge_detector.py      # השוואת AI probability vs market price
│   │   ├── whale_tracker.py      # מעקב אחרי ארנקים גדולים (top traders)
│   │   └── signals.py            # איחוד סיגנלים לציון כולל (composite score)
│   │
│   ├── strategy/                 # שכבת אסטרטגיה (Rules Engine)
│   │   ├── __init__.py
│   │   ├── rules_engine.py       # כל החוקים במקום אחד — קל לשנות פרמטרים
│   │   ├── sizing.py             # חישוב גודל פוזיציה (Kelly Criterion simplified)
│   │   └── portfolio.py          # ניהול Paper Portfolio (balance, positions, P&L)
│   │
│   ├── execution/                # שכבת ביצוע
│   │   ├── __init__.py
│   │   ├── paper_trader.py       # Paper trading — סימולציה מלאה בלי כסף אמיתי
│   │   └── live_trader.py        # PLACEHOLDER — Phase 2 (טריידים אמיתיים)
│   │
│   ├── notifications/            # שכבת התראות
│   │   ├── __init__.py
│   │   └── telegram_bot.py       # Telegram notifications + daily digest
│   │
│   └── api/                      # Backend API for dashboard
│       ├── __init__.py
│       └── server.py             # FastAPI server — מגיש data לדשבורד
│
├── dashboard/                    # Frontend React app
│   ├── package.json
│   ├── vite.config.ts
│   ├── src/
│   │   ├── App.tsx
│   │   ├── components/
│   │   │   ├── MarketScanner.tsx      # טבלת שווקים + ציוני edge
│   │   │   ├── Recommendations.tsx    # המלצות פעילות
│   │   │   ├── PaperPortfolio.tsx     # P&L tracker ויזואלי
│   │   │   ├── PerformanceChart.tsx   # גרף ביצועים לאורך זמן
│   │   │   └── WhaleActivity.tsx      # פעילות ארנקים גדולים
│   │   └── lib/
│   │       └── api.ts                 # API client
│   └── ...
│
├── scripts/
│   ├── scan_markets.py           # CLI: סריקת שווקים חד-פעמית
│   ├── run_daily.py              # CLI: הרצה יומית (scan + recommend + update P&L)
│   └── setup_telegram.py         # CLI: הגדרת Telegram bot
│
└── tests/
    ├── test_rules_engine.py
    ├── test_edge_detector.py
    └── test_paper_trader.py
```

---

## 🔑 קובץ .env.example

```env
# === Polymarket (Phase 1: read-only, no wallet needed) ===
# Gamma API is public, no key required
# CLOB read endpoints are also public

# === AI Analysis ===
ANTHROPIC_API_KEY=sk-ant-...         # Claude API for market analysis
# OR
OPENAI_API_KEY=sk-...                # Alternative: GPT-4 for analysis

# === Telegram Notifications ===
TELEGRAM_BOT_TOKEN=                  # From @BotFather
TELEGRAM_CHAT_ID=                    # Your personal chat ID

# === Paper Trading Config ===
PAPER_STARTING_BALANCE=200           # Starting virtual balance in USD
PAPER_MAX_POSITION_PCT=10            # Max % of balance per single trade
PAPER_MIN_EDGE_THRESHOLD=5           # Min edge % to trigger recommendation (AI prob - market price)

# === Scanning Config ===
SCAN_INTERVAL_MINUTES=60             # How often to scan for new opportunities
MIN_MARKET_LIQUIDITY=5000            # Min liquidity in USD to consider a market
MIN_HOURS_TO_EXPIRY=24               # Skip markets expiring within X hours

# === Phase 2 (לא פעיל עדיין) ===
# POLYGON_PRIVATE_KEY=               # Wallet private key — DO NOT FILL until Phase 2
# POLYMARKET_FUNDER_ADDRESS=         # Proxy/funder address
```

---

## 🧠 הלוגיקה המרכזית

### 1. Market Scanner (`market_scanner.py`)
```
סרוק את Gamma API → פילטר שווקים פעילים → 
מיין לפי: volume, liquidity, time to expiry →
החזר רשימה של שווקים שעומדים בקריטריונים הבסיסיים
```
- השתמש ב-endpoint: `GET https://gamma-api.polymarket.com/markets?active=true&closed=false`
- פרמטרים: `limit`, `order` (by volume24hr), `tag` (optional category filter)
- ללא צורך ב-authentication — Gamma API הוא public לגמרי

### 2. Edge Detector (`edge_detector.py`)
**זה הלב של המערכת:**
```
לכל שוק מעניין:
  1. קרא את השאלה + context מ-Gamma API
  2. שלח ל-Claude API עם prompt מובנה:
     "בהינתן [שאלת השוק] + [context/news], מה ההסתברות ל-Yes? תן מספר בין 0-100 עם confidence level ו-reasoning"
  3. השווה את הערכת ה-AI (למשל 72%) למחיר השוק (למשל 0.55 = 55%)
  4. Edge = AI_probability - market_price (כאן: +17%)
  5. אם Edge > MIN_EDGE_THRESHOLD → זו המלצה!
```

**Claude API prompt template:**
```
You are a prediction market analyst. Analyze this market and estimate the TRUE probability of the outcome.

Market Question: {question}
Current Market Price: {price} (= {price*100}% implied probability)
Market Description: {description}
Category: {category}
End Date: {end_date}
Current Volume: ${volume}

Based on your knowledge and reasoning:
1. What is your estimated probability (0-100%) for YES?
2. Confidence level: LOW / MEDIUM / HIGH
3. Key reasoning (2-3 bullet points)
4. Key risks to your estimate

Respond in JSON format:
{
  "probability": <number 0-100>,
  "confidence": "LOW|MEDIUM|HIGH",
  "reasoning": ["point1", "point2", "point3"],
  "risks": ["risk1", "risk2"],
  "recommended_side": "YES|NO|SKIP"
}
```

### 3. Whale Tracker (`whale_tracker.py`)
- שימוש ב-CLOB API (public endpoints) לצפות בטריידים גדולים
- `GET https://clob.polymarket.com/trades` — monitor large trades
- זיהוי דפוסים: כשכמה ארנקים גדולים קונים באותו כיוון = סיגנל חיובי
- **אופציונלי ב-MVP** — אפשר להוסיף בשלב 2

### 4. Rules Engine (`rules_engine.py`)
**כל הפרמטרים במקום אחד, קל לשנות:**

```python
@dataclass
class RiskParams:
    min_edge_pct: float = 5.0         # מינימום edge (AI vs market) להמלצה
    min_confidence: str = "MEDIUM"     # מינימום רמת ביטחון AI
    max_position_pct: float = 10.0    # מקסימום % מהבנקרול לפוזיציה בודדת
    max_open_positions: int = 5       # מקסימום פוזיציות פתוחות
    min_liquidity_usd: float = 5000   # מינימום נזילות בשוק
    min_hours_to_expiry: float = 24   # מינימום שעות לסגירת שוק
    max_market_price: float = 0.90    # לא לקנות YES מעל 90 סנט
    min_market_price: float = 0.10    # לא לקנות YES מתחת ל-10 סנט
    min_trade_usd: float = 5.0        # מינימום גודל טרייד
    max_trade_usd: float = 25.0       # מקסימום גודל טרייד
    bankroll_protection_pct: float = 5.0  # לא ליותר מ-5% מהבנקרול בטרייד אחד

def evaluate(recommendation, portfolio_state, risk_params) -> PassResult | FailResult:
    """מחזיר PASS/FAIL עם הסבר לכל כלל שנכשל"""
```

### 5. Paper Trader (`paper_trader.py`)
```
כשהמלצה עוברת את ה-Rules Engine:
  1. רשום "קנייה וירטואלית" ב-DB (מחיר, כמות, זמן, market_id)
  2. עדכן virtual balance
  3. שלח התראת Telegram: "🎯 המלצה חדשה: [שאלת השוק] | YES @ 0.55 | Edge: +17% | Size: $15"

כל שעה / כל הרצה:
  4. עדכן מחירי שוק עדכניים מ-Gamma API
  5. חשב unrealized P&L לכל פוזיציה
  6. סמן שווקים שנסגרו (resolved) → חשב realized P&L
  
דוח יומי ב-Telegram:
  "📊 סיכום יומי:
   פוזיציות פתוחות: 3
   P&L היום: +$12.50
   P&L כולל: +$45.20 (22.6% ROI)
   Win rate: 7/10 (70%)"
```

### 6. Dashboard API (`server.py`)
**FastAPI endpoints:**
```
GET /api/markets          # שווקים סרוקים + ציוני edge
GET /api/recommendations  # המלצות פעילות + היסטוריה
GET /api/portfolio        # Paper portfolio state + P&L
GET /api/portfolio/history # P&L over time (for chart)
GET /api/performance      # סטטיסטיקות: win rate, avg edge, ROI
POST /api/scan            # trigger manual scan
```

---

## 🚀 שלבי בנייה (סדר ביצוע)

### Phase 1: Foundation (יום 1-2)
1. אתחל פרויקט Python:
   - `mkdir C:\dev\github\personal\polymarket-scout && cd polymarket-scout`
   - `python -m venv .venv && .venv\Scripts\activate`
   - התקן dependencies: `pip install httpx fastapi uvicorn sqlalchemy anthropic python-telegram-bot python-dotenv pandas`
2. בנה `config.py` + `.env` + `.gitignore`
3. בנה `gamma_client.py` — wrapper ל-Gamma API (public, no auth)
4. בנה `models.py` + `db.py` — SQLite schema
5. בנה `market_scanner.py` — סריקה בסיסית
6. **בדוק**: הרץ `scripts/scan_markets.py` וראה שמחזיר שווקים פעילים

### Phase 2: AI Brain (יום 2-3)
1. בנה `edge_detector.py` עם Claude API integration
2. בנה `signals.py` — חישוב composite score
3. בנה `rules_engine.py` — כל החוקים
4. **בדוק**: הרץ scan + edge detection ובדוק שהמלצות הגיוניות

### Phase 3: Paper Trading (יום 3-4)
1. בנה `portfolio.py` — paper portfolio management
2. בנה `paper_trader.py` — סימולציה מלאה
3. בנה `run_daily.py` — script שמריץ הכל ביחד
4. **בדוק**: הרץ כמה "טריידים" וירטואליים, בדוק P&L

### Phase 4: Notifications (יום 4)
1. בנה `telegram_bot.py` — התראות + דוח יומי
2. הגדר `setup_telegram.py`
3. **בדוק**: קבל התראה ראשונה בטלגרם

### Phase 5: Dashboard (יום 5-6)
1. אתחל React app: `cd dashboard && npm create vite@latest . -- --template react-ts`
2. בנה components: MarketScanner, Recommendations, PaperPortfolio, PerformanceChart
3. חבר ל-FastAPI backend
4. **בדוק**: פתח localhost ותראה דשבורד מלא

### Phase 6: Refinement (שוטף)
1. הוסף whale_tracker
2. שפר AI prompts בהתבסס על ביצועים
3. הוסף backtesting (בדוק AI predictions מול תוצאות היסטוריות)
4. כשה-paper trading מוכיח ROI חיובי עקבי → שקול Phase 7: Live Trading

---

## ⚠️ כללים חשובים

1. **NEVER** שים private keys ב-code או ב-git. רק `.env` עם `.gitignore`
2. **Phase 1 הוא read-only** — אין צורך בארנק, אין צורך ב-USDC, אין סיכון
3. **Paper trading קודם** — לפחות 2-4 שבועות של paper trading לפני מעבר ל-live
4. **Gamma API הוא חינמי ו-public** — אין צורך ב-API key לשום קריאת data
5. **CLOB read endpoints גם public** — order book, prices, trades — הכל נגיש
6. ה-`rules_engine.py` צריך להיות **modular לחלוטין** — כל פרמטר ב-dataclass אחד שקל לשנות
7. **Windows compatibility** — כל הפקודות צריכות לעבוד ב-PowerShell. השתמש ב-`\` לנתיבים או `pathlib`
8. **Type hints everywhere** — Python עם type hints מלאים לכל פונקציה
9. **Logging** — כל פעולה חשובה נרשמת ל-log (Python logging module)
10. **Error handling** — API calls wrapped in try/except עם retry logic

---

## 📊 DB Schema (SQLAlchemy Models)

```
markets:
  id, condition_id, question, description, category, 
  end_date, outcome_yes_price, outcome_no_price,
  volume_24h, liquidity, last_scanned_at

recommendations:
  id, market_id, ai_probability, market_price_at_time,
  edge_pct, confidence, reasoning_json, recommended_side,
  composite_score, status (ACTIVE|EXECUTED|EXPIRED|SKIPPED),
  created_at

paper_trades:
  id, recommendation_id, market_id, side (YES|NO),
  entry_price, size_usd, shares, 
  current_price, unrealized_pnl,
  exit_price, realized_pnl, status (OPEN|CLOSED|RESOLVED),
  opened_at, closed_at

portfolio_snapshots:
  id, balance, total_pnl, open_positions_count,
  win_count, loss_count, snapshot_at
```

---

## 🎯 Definition of Done (MVP)

MVP מוכן כשאפשר:
1. ✅ להריץ `python scripts/run_daily.py` ולקבל רשימת המלצות
2. ✅ לראות בדשבורד localhost את ההמלצות עם ציוני edge
3. ✅ ה-paper trader עוקב אחרי מחירים ומחשב P&L
4. ✅ לקבל התראת Telegram על המלצה חדשה
5. ✅ לקבל סיכום יומי בטלגרם עם P&L ו-win rate
6. ✅ אחרי שבוע — לראות בגרף בדשבורד אם המערכת "עושה כסף" וירטואלית
