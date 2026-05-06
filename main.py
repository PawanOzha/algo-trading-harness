from __future__ import annotations

import os
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path

from loguru import logger

from beast_harness.config import Settings, load_settings
from beast_harness.daily_runtime import apply_kill_switch_effects, load_daily_stats, save_daily_stats
from beast_harness.gates import gate1_news, gate2_confluence
from beast_harness.kill_switch import KillSwitchStore
from beast_harness.loop import run_triple_check
from beast_harness.signal_log import append_signal_log
from beast_harness.streams import parse_beast_mind_md, stream_a_format, stream_b_retrieve
from data.market_feed import build_market_feed


def configure_logging() -> None:
    logger.remove()
    logger.add(sys.stderr, level="INFO", enqueue=True)


def run_iteration(settings: Settings, project_root: Path, chapters: dict[str, str], kill_store: KillSwitchStore) -> None:
    now = datetime.now(timezone.utc)
    today = date(year=now.year, month=now.month, day=now.day)

    stats = load_daily_stats(project_root / settings.daily_stats_path, today)
    stats = apply_kill_switch_effects(
        stats=stats,
        daily_loss_kill_pct=settings.daily_loss_kill_pct,
        kill_switch_hours=settings.kill_switch_hours,
        kill_store=kill_store,
        telegram_bot_token=settings.telegram_bot_token,
        telegram_chat_id=settings.telegram_chat_id,
        now_factory=lambda: datetime.now(timezone.utc),
    )
    save_daily_stats(project_root / settings.daily_stats_path, stats)

    if stats.kill_switch_active:
        logger.error("Kill switch active — refusing to scan (see {}).", settings.kill_switch_state_path)
        sys.exit(2)

    feed = build_market_feed(settings)
    market = feed.snapshot()

    g1 = gate1_news(
        symbol=settings.trading_symbol,
        market=market,
        mode=settings.news_feed_mode,
        manual_csv=(project_root / settings.news_manual_windows_csv).resolve()
        if settings.news_manual_windows_csv
        else None,
        http_url=settings.news_http_url,
        headers_json=settings.news_http_headers_json,
    )

    stream_snapshot = stream_a_format(market)
    match = stream_b_retrieve(market, chapters)

    record: dict = {
        "timestamp": now.isoformat(),
        "symbol": settings.trading_symbol,
        "market_snapshot": market.model_dump(mode="json"),
        "chapters_used": match.keys,
        "gate_1_passed": g1.ok,
        "blocked_by": None,
    }

    if not g1.ok:
        record.update(
            {
                "final_verdict": "BLOCKED",
                "blocked_by": "GATE_1",
                "draft_signal": None,
                "skeptic_rebuttal": None,
                "confluence_score": None,
                "gate_2_passed": None,
                "gate_3_passed": True,
            }
        )
        append_signal_log(project_root / settings.log_signals_path, record)
        if not settings.log_only_week1:
            logger.warning("Gate 1 blocked iteration: {}", g1.reason)
        return

    model_spec = f"ollama:{settings.ollama_model}"
    signal = run_triple_check(
        harness_mode=settings.harness_mode,
        model_spec=model_spec,
        max_risk_pct=settings.max_risk_pct,
        combined_chapters=match.combined_text,
        chapters_by_key=chapters,
        chapter_keys=match.keys,
        stream_a_snapshot=stream_snapshot,
        market=market,
    )

    score, gate2_ok = gate2_confluence(signal, market, settings.confluence_min_score)

    signal.confluence_score = score
    if signal.direction in ("BUY", "SELL") and not gate2_ok:
        signal.blocked_by = "GATE_2"
        signal.final_verdict = "BLOCKED"

    record.update(
        {
            "draft_signal": {
                "direction": signal.direction,
                "entry": signal.entry,
                "sl": signal.stop_loss,
                "tp": signal.take_profit,
            },
            "skeptic_rebuttal": signal.skeptic_rebuttal,
            "confluence_score": score,
            "gate_2_passed": gate2_ok or signal.direction == "NO_TRADE",
            "gate_3_passed": True,
            "final_verdict": signal.final_verdict or "BLOCKED",
            "blocked_by": signal.blocked_by,
            "full_trade_signal": signal.model_dump(mode="json"),
        }
    )
    append_signal_log(project_root / settings.log_signals_path, record)

    if signal.final_verdict == "APPROVED" and signal.direction in ("BUY", "SELL") and gate2_ok:
        stats.trades_taken += 1
        save_daily_stats(project_root / settings.daily_stats_path, stats)

    if not settings.log_only_week1:
        logger.info(
            "Scan result: {} | verdict={} | confluence={}",
            signal.direction,
            signal.final_verdict,
            score,
        )


def main() -> None:
    configure_logging()
    project_root = Path(__file__).resolve().parent

    settings = load_settings()

    os.environ.setdefault("OLLAMA_BASE_URL", settings.ollama_base_url)

    mind_path = settings.resolved_beast_mind_path(project_root)
    if not mind_path.exists():
        logger.error("beast_mind.md not found at {}", mind_path)
        sys.exit(1)

    text = mind_path.read_text(encoding="utf-8")
    chapters = parse_beast_mind_md(text)

    kill_store = KillSwitchStore(project_root / settings.kill_switch_state_path)

    logger.info("Beast Mind Harness starting — mode={}, market={}", settings.harness_mode, settings.market_data_source)

    while True:
        try:
            run_iteration(settings, project_root, chapters, kill_store)
        except KeyboardInterrupt:
            logger.info("Shutdown requested.")
            return
        except Exception as exc:  # noqa: BLE001
            logger.exception("Iteration error: {}", exc)
        time.sleep(max(5, settings.scan_interval_seconds))


if __name__ == "__main__":
    main()
