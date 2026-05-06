# Beast Mind Harness — End-to-End Build Plan
> **Model:** Phi-3.5-mini via Ollama (local) | **Framework:** PydanticAI | **Language:** Python 3.11+
> **Purpose:** A disciplined, rule-bound AI trading signal engine that cannot override your Beast Mind MD.

---

## 0. Philosophy — Why This Architecture Exists

A small model (SLM) like Phi-3.5 has ~3.8B parameters. It is fast, local, and cheap. But it will hallucinate under emotional market pressure if given raw freedom. The harness exists to make that irrelevant.

**The harness is the real brain. The model is just the language processor.**

Every decision gate, every confluence check, every kill switch is pure Python — deterministic, testable, and unbypassable by the model. The model only does two jobs: (1) draft a trade idea and (2) argue against it. Everything else is code.

---

## 1. Project Structure

```
beast_harness/
│
├── beast_mind.md             ← Your trading rulebook (structured by chapters)
├── main.py                   ← Entry point — runs the harness loop
│
├── harness/
│   ├── __init__.py
│   ├── agent.py              ← PydanticAI agent definition + tools
│   ├── streams.py            ← Stream A (market data) + Stream B (MD retrieval)
│   ├── gates.py              ← Gate 1, Gate 2, Gate 3 — hard-coded safety logic
│   ├── loop.py               ← Triple-check loop orchestrator
│   └── models.py             ← Pydantic data models (MarketData, TradeSignal, etc.)
│
├── data/
│   ├── market_feed.py        ← Connects to your broker/exchange API
│   └── news_feed.py          ← Fetches high-impact news calendar
│
├── logs/
│   └── signals.jsonl         ← Every signal logged (approved or blocked)
│
└── tests/
    ├── test_gates.py
    └── test_streams.py
```

---

## 2. Beast Mind MD — How to Structure It for Retrieval

Your `beast_mind.md` is not a diary. It is a **searchable rulebook**. The harness pulls chapters from it by keyword. Every chapter must have a machine-readable header.

### Required Chapter Format

```markdown
## [CHAPTER_KEY] Chapter Title

**Applies when:** {condition description}
**Confluence rules:**
- Rule 1: ...
- Rule 2: ...
- Rule 3: ...

**Red flags (traps):**
- Trap 1: ...
- Trap 2: ...
```

### Mandatory Chapters You Must Write

| Chapter Key | When It Is Pulled |
|---|---|
| `BREAKOUT` | Price approaching key level + volume spike |
| `REVERSAL` | Divergence detected on RSI/MACD |
| `RISK_MANAGEMENT` | Always pulled — every single trade |
| `SESSION_FILTER` | Pulled at session open/close times |
| `TREND_FOLLOWING` | When ADX > 25 and price above 200 EMA |
| `VOLATILITY` | When ATR expands > 1.5x average |
| `AVOID` | Low volume, choppy market, news window |

**Rule:** Every chapter must have a `Red flags` section. The Skeptic loop uses this section to argue against the trade.

---

## 3. Data Models — Define Before You Code

File: `harness/models.py`

Define these Pydantic models first. They are the language the entire system speaks.

```
MarketData:
  - symbol: str             (e.g. "EURUSD")
  - price: float
  - volume: float
  - rsi_14: float
  - atr_14: float
  - adx: float
  - ema_200: float
  - session: str            ("london" | "new_york" | "tokyo" | "overlap")
  - timestamp: datetime

TradeSignal:
  - direction: str          ("BUY" | "SELL" | "NO_TRADE")
  - entry: float
  - stop_loss: float
  - take_profit: float
  - confluence_score: int   (0–5, how many rules are met)
  - reasoning: str          (model's justification)
  - skeptic_rebuttal: str   (model's argument against itself)
  - final_verdict: str      ("APPROVED" | "BLOCKED")
  - blocked_by: str | None  ("GATE_1" | "GATE_2" | "GATE_3" | None)

DailyStats:
  - date: date
  - pnl_pct: float          (running P&L % for the day)
  - trades_taken: int
  - kill_switch_active: bool
  - kill_switch_expires: datetime | None
```

---

## 4. Stream A — Market Perception

File: `harness/streams.py` → `class StreamA`

**What it does:** Fetches live market data and formats it into a clean, compact prompt string for the model. The model must never receive raw JSON — it receives a structured narrative.

### Output Format (what the model sees)

```
=== MARKET SNAPSHOT [EURUSD | 2024-01-15 14:32 UTC] ===
Session    : London/New York Overlap
Price      : 1.08432
RSI(14)    : 67.4  [Approaching overbought]
ATR(14)    : 0.00089  [Volatility: Normal]
ADX        : 31.2  [Trend: Strong]
Volume     : 142,000  [Above 20-period avg: YES]
EMA(200)   : 1.07890  [Price is ABOVE EMA — Bullish bias]
```

**Implementation notes:**
- Pull data from your broker API (OANDA, Interactive Brokers, Alpaca, or MT5 via Python bridge)
- Calculate indicators using `pandas-ta` or `ta-lib` — do not ask the model to calculate them
- The model receives **only this formatted string** — never raw OHLCV data

---

## 5. Stream B — Beast Mind Retrieval

File: `harness/streams.py` → `class StreamB`

**What it does:** Reads your `beast_mind.md` and returns only the relevant chapters based on current market conditions. This is RAG (Retrieval-Augmented Generation) without a vector database — simple keyword/condition matching.

### Retrieval Logic (decision tree)

```
IF ATR > 1.5x average         → pull VOLATILITY + RISK_MANAGEMENT
IF RSI > 70 or RSI < 30       → pull REVERSAL + RISK_MANAGEMENT
IF price near key level        → pull BREAKOUT + RISK_MANAGEMENT
IF ADX > 25 and above EMA200  → pull TREND_FOLLOWING + RISK_MANAGEMENT
IF session is open/close       → pull SESSION_FILTER
IF volume < 50% of average    → pull AVOID
ALWAYS                         → pull RISK_MANAGEMENT
```

**Implementation notes:**
- Parse your MD file into a Python dict: `{chapter_key: chapter_text}` on startup
- StreamB returns a combined string of matched chapters — maximum 1500 tokens
- If more than 3 chapters match, prioritize: `RISK_MANAGEMENT` > `AVOID` > everything else
- Never dump the entire MD into the model prompt

---

## 6. The PydanticAI Agent

File: `harness/agent.py`

**The agent is a constrained worker. It has exactly 2 tools it must use:**

### Tool 1: `consult_beast_mind`
- Input: a natural language query (e.g. "Is a breakout valid here?")
- Action: searches the currently loaded Beast Mind chapters (from Stream B)
- Returns: the matching text passages

### Tool 2: `verify_risk_limits`
- Input: entry price + stop loss price
- Action: calculates risk % = `abs(entry - stop_loss) / entry`
- Returns: "APPROVED" or "REJECTED: Risk too high"
- This is **deterministic** — the model cannot override it

### System Prompt Structure

```
You are the TRADING BEAST. You think slowly and carefully.

Your trading mind is defined entirely by the BeastMind rules provided to you.
You have NO opinions of your own. You do NOT trade on excitement.
You only approve a trade when confluence is undeniable.

You MUST call consult_beast_mind before proposing any trade.
You MUST call verify_risk_limits before finalizing any trade.

If the rules say NO, you say NO — no exceptions.
```

### Model Selection

| Model | Use Case | How to Run |
|---|---|---|
| `phi3.5` (3.8B) | Fast, cheap, good instruction following | `ollama run phi3.5` |
| `mistral:7b` | Better reasoning, slower | `ollama run mistral` |
| `llama3.1:8b` | Best quality among small models | `ollama run llama3.1` |

**Recommendation:** Start with `phi3.5`. If signal quality is poor after 30 days of paper trading, upgrade to `llama3.1:8b`. Both run on a machine with 8GB RAM.

PydanticAI connects to Ollama via: `model='ollama:phi3.5'`

---

## 7. The Triple-Check Loop

File: `harness/loop.py`

This is the orchestrator. It runs three sequential model calls for every potential signal.

### Step 1 — Draft

```
Prompt to model:
  [Stream A snapshot]
  [Stream B chapters]
  "Based on the Beast Mind rules, analyze this market.
   If there is a valid setup, propose: direction, entry, stop loss, take profit.
   You MUST use consult_beast_mind first. You MUST call verify_risk_limits before finalizing."

Expected output: TradeSignal (direction, entry, SL, TP, reasoning)
```

### Step 2 — Skeptic (Cross-Examiner)

```
Prompt to model:
  [Same Stream A snapshot]
  [Same Stream B chapters]
  [The draft signal from Step 1]
  "You are now the Devil's Advocate. Search the 'Red Flags' sections of the Beast Mind.
   Find every reason this trade is a TRAP. Be brutal. Find at least 2 reasons.
   If you cannot find 2 valid red flags, say so explicitly."

Expected output: skeptic_rebuttal (string)
```

### Step 3 — Final Verdict

```
Prompt to model:
  [Draft signal]
  [Skeptic rebuttal]
  "Read both arguments. Do the red flags invalidate the setup?
   If yes: output NO_TRADE with reason.
   If no: confirm the trade with your final justification."

Expected output: final TradeSignal with verdict
```

**Key rule:** If the skeptic finds a red flag from the `AVOID` chapter, the loop immediately returns `NO_TRADE` — no Step 3 needed.

---

## 8. Hard-Coded Safety Gates

File: `harness/gates.py`

These are pure Python functions. The model never touches them. They run **before** the loop (Gate 1) and **after** the loop (Gate 2, Gate 3).

### Gate 1 — News Filter (runs BEFORE the loop)

```
Function: check_news_window(symbol, timestamp) → bool

Logic:
  1. Fetch economic calendar from ForexFactory or Investing.com API
  2. Filter for HIGH impact events in the next 30 minutes
  3. Filter for events affecting the current symbol's currencies
  4. If any match found → return False (harness skips the loop entirely)
  5. Log: "GATE_1_BLOCKED: FOMC in 18 minutes"

Returns: True (safe to proceed) | False (blocked)
```

**Data source options:** ForexFactory RSS feed, Tradingeconomics API, or a manually maintained CSV of known events updated weekly.

### Gate 2 — Confluence Counter (runs AFTER Step 3)

```
Function: check_confluence(signal: TradeSignal, market: MarketData) → int

Confluence rules to check (customize to your Beast Mind):
  Rule 1: RSI confirms direction (>60 for BUY, <40 for SELL)           → +1
  Rule 2: Price above/below EMA 200 confirms direction                  → +1
  Rule 3: ADX > 25 (trend is strong enough)                            → +1
  Rule 4: Volume above 20-period average                               → +1
  Rule 5: ATR within acceptable range (not too low, not spiking)       → +1

If score < 4 → block signal, return GATE_2_BLOCKED
If score >= 4 → pass signal through
```

**Critical:** The confluence rules are YOUR rules from your Beast Mind. The code just counts them. Update this as your strategy evolves.

### Gate 3 — Kill Switch (runs every time a trade closes)

```
Function: check_kill_switch(daily_stats: DailyStats) → bool

Logic:
  IF daily_stats.pnl_pct <= -3.0:
    Set kill_switch_active = True
    Set kill_switch_expires = now + 24 hours
    Lock API keys (set them to None in environment)
    Log: "KILL_SWITCH_ACTIVATED: -3.2% daily loss"
    Send alert (Telegram, email, or push notification)
    Return True (system is locked)

  IF kill_switch_active AND now < kill_switch_expires:
    Return True (still locked)

  Return False (normal operation)
```

**The kill switch must check at startup** — if it was activated yesterday and 24h hasn't passed, the harness refuses to run.

---

## 9. Main Loop — How It All Fits Together

File: `main.py`

```
Startup:
  1. Load beast_mind.md into memory (parse chapters)
  2. Check kill switch status — if active, exit with message
  3. Initialize daily_stats for today

Every N seconds (your scan interval — recommend 60s for swing, 5s for scalp):
  1. Fetch MarketData via Stream A
  2. Run Gate 1 (news filter) → if blocked, log and wait
  3. Fetch relevant chapters via Stream B
  4. Run Triple-Check Loop (Steps 1, 2, 3)
  5. Run Gate 2 (confluence counter) → if blocked, log and continue
  6. If signal is APPROVED:
       a. Log full TradeSignal to signals.jsonl
       b. Display signal with full reasoning
       c. (Optional) Send order to broker API
  7. After trade closes: update daily_stats, run Gate 3
  8. Sleep until next interval
```

---

## 10. Logging — What to Record

Every signal — approved or blocked — must be logged. This is your backtesting data.

### Log format (signals.jsonl — one JSON per line)

```json
{
  "timestamp": "2024-01-15T14:32:00Z",
  "symbol": "EURUSD",
  "market_snapshot": { ...MarketData... },
  "chapters_used": ["BREAKOUT", "RISK_MANAGEMENT"],
  "draft_signal": { "direction": "BUY", "entry": 1.08432, "sl": 1.08200 },
  "skeptic_rebuttal": "The RSI is approaching overbought at 67.4...",
  "confluence_score": 4,
  "gate_1_passed": true,
  "gate_2_passed": true,
  "gate_3_passed": true,
  "final_verdict": "APPROVED",
  "blocked_by": null
}
```

---

## 11. Paper Trading Phase — 30-Day Protocol

**Do not touch live money until this is complete.**

| Week | Goal |
|---|---|
| Week 1 | Run harness in log-only mode. No signals displayed. Fix bugs. |
| Week 2 | Display signals but do NOT execute. Manually track if they were right. |
| Week 3 | Count: How often does Gate 2 block? Is the confluence threshold too tight or too loose? Adjust. |
| Week 4 | Connect to a paper trading account (OANDA practice, Alpaca paper). Execute signals automatically. |

**After 30 days, answer these questions from your logs:**
- Win rate of APPROVED signals?
- How often did Gate 1 block a bad trade?
- How often did Gate 2 block a good trade (false negative)?
- Did the Skeptic loop improve signal quality vs. just using the Draft?

---

## 12. Dependencies

```
pydantic-ai          ← Agent framework
pydantic             ← Data models
ollama               ← Local model runner (install separately)
pandas-ta            ← Technical indicators
httpx                ← Async HTTP for news/broker APIs
loguru               ← Clean logging
python-dotenv        ← API key management
```

Install Ollama separately from https://ollama.com, then: `ollama pull phi3.5`

---

## 13. Build Order — Do Not Skip Steps

```
Phase 1: Foundation
  [ ] Write beast_mind.md with all 7 chapters + red flags
  [ ] Define all Pydantic models (models.py)
  [ ] Build Stream A with real or mock market data
  [ ] Test: can you print a formatted market snapshot?

Phase 2: Retrieval
  [ ] Build Stream B chapter parser
  [ ] Test: given RSI=72, does it return REVERSAL + RISK_MANAGEMENT?

Phase 3: Agent
  [ ] Set up Ollama + Phi-3.5 locally
  [ ] Build the PydanticAI agent with 2 tools
  [ ] Test: does the model call the tools or try to answer directly?

Phase 4: Gates
  [ ] Build Gate 1 with a real or mock news feed
  [ ] Build Gate 2 confluence counter against your rules
  [ ] Build Gate 3 kill switch with file-based persistence
  [ ] Test each gate independently with unit tests

Phase 5: Loop
  [ ] Wire the Triple-Check Loop
  [ ] Test end-to-end with mock data
  [ ] Verify skeptic rebuttal actually changes some signals to NO_TRADE

Phase 6: Paper Trade
  [ ] 30-day paper trading protocol (see Section 11)
  [ ] Review logs, tune confluence threshold
  [ ] Only then: connect live broker API
```

---

## 14. Key Principles — Never Forget

1. **The harness is the brain.** The model is just a language layer. If you ever feel the urge to let the model bypass a gate "just this once" — that is the emotion the architecture was built to prevent.

2. **Your Beast Mind MD is the ceiling.** The harness cannot be smarter than the rules inside it. A weak MD produces weak signals. Review and improve it monthly.

3. **Gate 3 is sacred.** A -3% day means something broke — your strategy, your data, or your MD. The 24-hour lockout forces you to investigate before re-entering.

4. **Log everything.** You cannot improve what you cannot measure. Every blocked signal is as valuable as every approved one.

5. **Small model, tight harness = better than large model, loose harness.** Phi-3.5 inside this architecture will outperform GPT-4 with no constraints. Discipline beats intelligence in trading.
