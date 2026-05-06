from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone

from beast_harness.models import MarketData, SessionName

CHAPTER_HEADER = re.compile(r"^## \[(?P<key>[A-Z0-9_]+)\] (?P<title>.+)$", re.MULTILINE)


def parse_beast_mind_md(text: str) -> dict[str, str]:
    """Split beast_mind.md into chapters keyed by CHAPTER_KEY."""
    matches = list(CHAPTER_HEADER.finditer(text))
    chapters: dict[str, str] = {}
    if not matches:
        return chapters
    for i, m in enumerate(matches):
        key = m.group("key").strip().upper()
        start = m.start()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[start:end].strip()
        chapters[key] = body
    return chapters


def utc_session(ts: datetime) -> SessionName:
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    else:
        ts = ts.astimezone(timezone.utc)
    h = ts.hour + ts.minute / 60

    london = (7 <= h < 16)
    tokyo = (0 <= h < 9)
    ny = (13 <= h < 22)
    overlap_ln = (12 <= h < 16)

    if overlap_ln:
        return "overlap"
    if london:
        return "london"
    if ny:
        return "new_york"
    if tokyo:
        return "tokyo"
    return "off_hours"


@dataclass
class StreamMatch:
    keys: list[str]
    combined_text: str


def stream_b_retrieve(market: MarketData, chapters: dict[str, str]) -> StreamMatch:
    """Keyword/condition retrieval (plan §5). Caps length by chapter count priority."""
    keys: list[str] = []
    vol = market.volume
    vol_avg = market.volume_avg_20 or vol
    atr = market.atr_14
    atr_avg = market.atr_avg_20 or atr

    rsi = market.rsi_14
    adx = market.adx
    price = market.price
    ema200 = market.ema_200

    if atr_avg and atr >= 1.5 * atr_avg:
        keys.append("VOLATILITY")
    if rsi > 70 or rsi < 30:
        keys.append("REVERSAL")
    breakout_zone = False
    if ema200 and abs(price - ema200) / ema200 < 0.002:
        breakout_zone = True
    if breakout_zone:
        keys.append("BREAKOUT")
    if adx > 25 and price > ema200:
        keys.append("TREND_FOLLOWING")
    if adx > 25 and price < ema200:
        keys.append("TREND_FOLLOWING")

    utc_ts = market.timestamp.astimezone(timezone.utc) if market.timestamp.tzinfo else market.timestamp.replace(
        tzinfo=timezone.utc
    )
    if utc_ts.hour in (7, 13, 0) and utc_ts.minute < 30:
        keys.append("SESSION_FILTER")

    if vol_avg and vol < 0.5 * vol_avg:
        keys.append("AVOID")

    keys.append("RISK_MANAGEMENT")

    keys = list(dict.fromkeys(keys))

    if len(keys) > 3:
        priority = {"RISK_MANAGEMENT": 0, "AVOID": 1}
        keys_sorted = sorted(keys, key=lambda k: (priority.get(k, 99), k))
        risk = [k for k in keys_sorted if k == "RISK_MANAGEMENT"]
        avoid = [k for k in keys_sorted if k == "AVOID"]
        rest = [k for k in keys_sorted if k not in {"RISK_MANAGEMENT", "AVOID"}][:2]
        keys = [*risk, *avoid, *sorted(rest)]

    parts: list[str] = []
    for k in keys:
        parts.append(chapters.get(k, f"## [{k}] (missing chapter in beast_mind.md)"))
    combined = "\n\n---\n\n".join(parts)
    approx_chars = len(combined)
    max_chars = 6000  # rough cap ~1500 tokens
    if approx_chars > max_chars:
        combined = combined[:max_chars] + "\n… [truncated]"

    return StreamMatch(keys=keys, combined_text=combined)


def stream_a_format(market: MarketData) -> str:
    vol_note = ""
    if market.volume_avg_20:
        above = market.volume >= market.volume_avg_20
        vol_note = f"\nVolume     : {market.volume:,.0f}  [Above 20-period avg: {'YES' if above else 'NO'}]"
    else:
        vol_note = f"\nVolume     : {market.volume:,.0f}"

    rsi_note = ""
    if market.rsi_14 > 65:
        rsi_note = "  [Approaching overbought]"
    elif market.rsi_14 < 35:
        rsi_note = "  [Approaching oversold]"

    atr_note = "  [Volatility: Normal]"
    if market.atr_avg_20:
        if market.atr_14 > 1.5 * market.atr_avg_20:
            atr_note = "  [Volatility: Expanded]"
        elif market.atr_14 < 0.7 * market.atr_avg_20:
            atr_note = "  [Volatility: Compressed]"

    adx_note = "  [Trend: Weak]"
    if market.adx > 25:
        adx_note = "  [Trend: Strong]"

    ema_bias = "Flat / mixed"
    if market.price > market.ema_200:
        ema_bias = "Price is ABOVE EMA — Bullish bias"
    elif market.price < market.ema_200:
        ema_bias = "Price is BELOW EMA — Bearish bias"

    ts = market.timestamp
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    ts_s = ts.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    session_label = {
        "london": "London",
        "new_york": "New York",
        "tokyo": "Tokyo",
        "overlap": "London/New York Overlap",
        "off_hours": "Off-hours / Other",
    }[market.session]

    return (
        f"=== MARKET SNAPSHOT [{market.symbol} | {ts_s}] ===\n"
        f"Session    : {session_label}\n"
        f"Price      : {market.price:.5f}\n"
        f"RSI(14)    : {market.rsi_14:.1f}{rsi_note}\n"
        f"ATR(14)    : {market.atr_14:.5f}{atr_note}\n"
        f"ADX        : {market.adx:.1f}{adx_note}\n"
        f"{vol_note.strip()}\n"
        f"EMA(200)   : {market.ema_200:.5f}  [{ema_bias}]"
    )
