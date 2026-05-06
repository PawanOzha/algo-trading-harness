from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


SessionName = Literal["london", "new_york", "tokyo", "overlap", "off_hours"]
Direction = Literal["BUY", "SELL", "NO_TRADE"]
Verdict = Literal["APPROVED", "BLOCKED"]
GateBlock = Literal["GATE_1", "GATE_2", "GATE_3"]


class MarketData(BaseModel):
    symbol: str
    price: float
    volume: float
    rsi_14: float
    atr_14: float
    adx: float
    ema_200: float
    session: SessionName
    timestamp: datetime
    volume_avg_20: float | None = None
    atr_avg_20: float | None = None


class TradeSignal(BaseModel):
    direction: Direction
    entry: float | None = None
    stop_loss: float | None = None
    take_profit: float | None = None
    confluence_score: int = Field(default=0, ge=0, le=10)
    reasoning: str = ""
    skeptic_rebuttal: str = ""
    final_verdict: Verdict | None = None
    blocked_by: GateBlock | None = None


class DailyStats(BaseModel):
    date: date
    pnl_pct: float = 0.0
    trades_taken: int = 0
    kill_switch_active: bool = False
    kill_switch_expires: datetime | None = None


class DraftSignal(BaseModel):
    direction: Direction
    entry: float | None = None
    stop_loss: float | None = None
    take_profit: float | None = None
    confluence_score: int = Field(default=0, ge=0, le=10)
    reasoning: str = ""


class SkepticResult(BaseModel):
    rebuttal: str
    avoid_chapter_red_flag_triggered: bool = False


class FinalSignalDecision(BaseModel):
    direction: Direction
    entry: float | None = None
    stop_loss: float | None = None
    take_profit: float | None = None
    reasoning: str
    final_verdict: Verdict
