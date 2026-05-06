This document summarizes what was implemented from `beast_mind_harness_plan.md` inside the `c:\Users\pawna\OneDrive\Desktop\Aivex` workspace.

## Layout

```
Aivex/
├── main.py                    # Harness entry loop
├── requirements.txt           # Dependencies (pandas-ta excluded; indicators in-code)
├── .env.local                 # Your local knobs (paths, MT5, Ollama, news, alerts)
├── beast_harness/
│   ├── beast_mind.md          # Starter rulebook (replace with yours)
│   ├── config.py              # pydantic-settings loader (.env.local + .env)
│   ├── models.py              # MarketData, TradeSignal, DailyStats + LLM payloads
│   ├── indicators.py          # RSI/ATR/ADX/EMA via pandas Wilder-like smoothing
│   ├── streams.py             # Stream A formatting + Stream B keyword retrieval
│   ├── gates.py               # Gate 1 (news) + Gate 2 (confluence counter)
│   ├── kill_switch.py         # Kill state JSON persistence + startup guard helper
│   ├── daily_runtime.py       # Daily stats file + kill logic + optional Telegram
│   ├── agent.py               # PydanticAI agents (draft / skeptic / final) + tools
│   ├── loop.py                # Triple-check orchestration (live + mock fallback)
│   └── signal_log.py          # JSONL append helper
├── data/
│   ├── market_feed.py         # Mock synthetic feed + optional MT5 snapshot path
│   └── news_feed.py           # Gate 1 data: mock / CSV / HTTP JSON windows
├── logs/                      # Created at runtime (gitignored patterns)
└── tests/                     # unittest smoke tests
```

## Configuration (`.env.local`)

The loader reads **`.env.local` first**, then `.env` (see `beast_harness/config.py`). Key fields you should verify:

| Variable | Role |
|----------|------|
| `BEAST_MIND_PATH` | Path to your rulebook markdown (defaults to bundled template). |
| `HARNESS_MODE` | `mock` (no Ollama, deterministic loop) or `live` (PydanticAI + Ollama). |
| `OLLAMA_BASE_URL` / `OLLAMA_MODEL` | Local OpenAI-compatible Ollama endpoint + tag (e.g. `phi3.5`). |
| `MARKET_DATA_SOURCE` | `mock` or `mt5`. |
| `MT5_*` | Terminal path, login, password, server, symbol, timeframe, bars. |
| `NEWS_FEED_MODE` | `mock` (never blocks), `manual` (CSV windows), or `http` (JSON URL). |
| `MAX_RISK_PCT`, `CONFLUENCE_MIN_SCORE` | Tool risk cap + Gate 2 minimum score (default 4). |
| Kill switch / stats | `DAILY_LOSS_KILL_PCT`, `KILL_SWITCH_HOURS`, `KILL_SWITCH_STATE_PATH`, `daily_stats_path` |

**Note:** The official MetaTrader5 wheel currently targets Python **below 3.14**. If `MARKET_DATA_SOURCE=mt5` fails to import or install, stay on **`mock`** or use Python 3.11–3.12 with `pip install MetaTrader5` (see `.env.local` comments).

## Pipeline behavior (`main.py`)

1. Loads `beast_mind.md` chapters via `## [KEY]` headers (`parse_beast_mind_md`).
2. Applies **Gate 3** logic through `daily_stats.json` + `kill_switch_state.json` (`apply_kill_switch_effects`). Active kill → process exits (`sys.exit(2)`).
3. Pulls **`MarketData`** via `MockMarketFeed` or `MT5MarketFeed` (`data/market_feed.py`) with RSI/ATR/ADX/EMA computed in-process.
4. **Gate 1** consults `data/news_feed.py` (mock/manual/http).
5. **Stream A** formats the narrative snapshot; **Stream B** selects chapters per the plan’s decision tree (keyword/condition style, not vector RAG).
6. **Triple-check loop** (`beast_harness/loop.py`):
   - `mock` mode: deterministic heuristic path (for verification without Ollama).
   - `live` mode: three PydanticAI runs (`draft` with tools, `skeptic` structured, `final` structured). On LLM failure, logs and **falls back to mock** so the process keeps running.
7. **Gate 2** recomputes confluence in pure Python and can override an LLM “APPROVED” verdict (sets `blocked_by=GATE_2`).
8. Every iteration appends a JSON line to `logs/signals.jsonl` via `append_signal_log`.

## Tools (LLM path)

- `consult_beast_mind` — paragraph keyword match over the Stream B bundle (deterministic post-filter).
- `verify_risk_limits` — `abs(entry - stop) / abs(entry)` compared to `MAX_RISK_PCT`.

## What is intentionally partial / operator-driven

- **Broker order routing** is not wired; only signal JSONL + console logs. Add your execution layer after review.
- **Daily PnL for kill switch** is read from `logs/daily_stats.json` — update `pnl_pct` from your ledger when you wire real fills; until then defaults keep the harness running.
- **News “HIGH impact”** is modeled as bounded time windows (CSV/HTTP) rather than scraping ForexFactory.

## Running

```powershell
cd c:\Users\pawna\OneDrive\Desktop\Aivex
pip install -r requirements.txt   # optionally add MetaTrader5 on supported Python versions
python main.py
```

Tests:

```powershell
python -m unittest discover -s tests -p "test_*.py"
```

## divergence from literal plan wording

- `pandas-ta` was replaced by `beast_harness/indicators.py` so installs succeed on newer Python builds that block `pandas-ta`/`numba` wheels.
- `Gate 3` enforcement is centralized in `daily_runtime.py` + `logs/kill_switch_state.json`; automatic PnL on close requires your broker/event hookup.
