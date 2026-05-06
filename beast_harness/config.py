from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env.local", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    beast_mind_path: Path = Field(
        default=Path("beast_harness/beast_mind.md"),
        description="Path to beast_mind.md rulebook",
    )

    harness_mode: Literal["live", "mock"] = "mock"
    ollama_base_url: str = "http://127.0.0.1:11434/v1"
    ollama_model: str = "phi3.5"

    market_data_source: Literal["mock", "mt5"] = "mock"
    trading_symbol: str = "EURUSD"
    mt5_terminal_path: str = ""
    mt5_login: str = ""
    mt5_password: str = ""
    mt5_server: str = ""
    mt5_timeframe: str = "M15"
    mt5_bars: int = 500

    scan_interval_seconds: int = 60
    log_signals_path: Path = Path("logs/signals.jsonl")

    max_risk_pct: float = 0.02
    confluence_min_score: int = 4
    daily_loss_kill_pct: float = -3.0
    kill_switch_hours: int = 24
    kill_switch_state_path: Path = Path("logs/kill_switch_state.json")
    daily_stats_path: Path = Path("logs/daily_stats.json")

    news_feed_mode: Literal["mock", "manual", "http"] = "mock"
    news_manual_windows_csv: Path | None = None
    news_http_url: str = ""
    news_http_headers_json: str = "{}"

    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    log_only_week1: bool = False

    def resolved_beast_mind_path(self, project_root: Path) -> Path:
        p = self.beast_mind_path
        if p.is_absolute():
            return p
        return (project_root / p).resolve()


def load_settings() -> Settings:
    return Settings()
