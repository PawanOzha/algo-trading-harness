from __future__ import annotations

from dataclasses import dataclass

from loguru import logger

from beast_harness.models import MarketData, TradeSignal
from data.news_feed import check_news_window


@dataclass
class Gate1Result:
    ok: bool
    reason: str | None = None


def gate1_news(
    *,
    symbol: str,
    market: MarketData,
    mode: str,
    manual_csv,
    http_url: str,
    headers_json: str,
) -> Gate1Result:
    safe, reason = check_news_window(
        symbol=symbol,
        ts=market.timestamp,
        mode=mode,
        manual_csv=manual_csv,
        http_url=http_url,
        headers_json=headers_json,
    )
    if not safe:
        logger.info("GATE_1_BLOCKED: {}", reason)
        return Gate1Result(ok=False, reason=reason)
    return Gate1Result(ok=True)


def gate2_confluence(signal: TradeSignal, market: MarketData, min_score: int) -> tuple[int, bool]:
    """Return (score, passed). Plan §8 Gate 2."""
    if signal.direction == "NO_TRADE":
        return 0, True

    score = 0
    if signal.direction == "BUY":
        if market.rsi_14 > 60:
            score += 1
        if market.price > market.ema_200:
            score += 1
    elif signal.direction == "SELL":
        if market.rsi_14 < 40:
            score += 1
        if market.price < market.ema_200:
            score += 1

    if market.adx > 25:
        score += 1

    if market.volume_avg_20 and market.volume >= market.volume_avg_20:
        score += 1

    if market.atr_avg_20:
        lo = 0.7 * market.atr_avg_20
        hi = 1.5 * market.atr_avg_20
        if lo <= market.atr_14 <= hi:
            score += 1

    return score, score >= min_score
