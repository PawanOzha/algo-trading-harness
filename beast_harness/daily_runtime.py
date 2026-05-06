from __future__ import annotations

from datetime import date
from pathlib import Path

from loguru import logger

from beast_harness.kill_switch import KillSwitchStore
from beast_harness.models import DailyStats


def notify_telegram_sync(token: str, chat_id: str, text: str) -> None:
    if not token or not chat_id:
        return
    try:
        import httpx

        url = f"https://api.telegram.org/bot{token}/sendMessage"
        payload = {"chat_id": chat_id, "text": text[:3900]}
        with httpx.Client(timeout=10.0) as client:
            client.post(url, json=payload)
    except Exception as e:  # noqa: BLE001
        logger.warning("Telegram alert failed: {}", e)


def load_daily_stats(path: Path, today: date) -> DailyStats:
    import json
    from datetime import datetime, timezone

    if not path.exists():
        return DailyStats(date=today)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("date") != today.isoformat():
            return DailyStats(date=today)
        exp_raw = data.get("kill_switch_expires")
        if exp_raw:
            er = str(exp_raw).replace("Z", "+00:00")
            exp = datetime.fromisoformat(er)
            exp = exp if exp.tzinfo else exp.replace(tzinfo=timezone.utc)
        else:
            exp = None
        return DailyStats(
            date=today,
            pnl_pct=float(data.get("pnl_pct", 0.0)),
            trades_taken=int(data.get("trades_taken", 0)),
            kill_switch_active=bool(data.get("kill_switch_active", False)),
            kill_switch_expires=exp,
        )
    except Exception:  # noqa: BLE001
        return DailyStats(date=today)


def save_daily_stats(path: Path, stats: DailyStats) -> None:
    import json
    from datetime import datetime

    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "date": stats.date.isoformat(),
        "pnl_pct": stats.pnl_pct,
        "trades_taken": stats.trades_taken,
        "kill_switch_active": stats.kill_switch_active,
        "kill_switch_expires": stats.kill_switch_expires.isoformat() if stats.kill_switch_expires else None,
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def apply_kill_switch_effects(
    *,
    stats: DailyStats,
    daily_loss_kill_pct: float,
    kill_switch_hours: int,
    kill_store: KillSwitchStore,
    telegram_bot_token: str,
    telegram_chat_id: str,
    now_factory,
) -> DailyStats:
    from datetime import datetime, timedelta, timezone

    def _parse_iso_utc(value: str) -> datetime:
        s = value.replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)

    now = now_factory()
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    now_u = now.astimezone(timezone.utc)

    active_until = kill_store.load()
    if active_until:
        expires = _parse_iso_utc(active_until.expires_iso)
        if now_u < expires:
            stats.kill_switch_active = True
            stats.kill_switch_expires = expires
            return stats
        kill_store.clear()

    stats.kill_switch_active = False
    stats.kill_switch_expires = None

    if stats.pnl_pct <= daily_loss_kill_pct:
        until = now_u + timedelta(hours=kill_switch_hours)
        kill_store.save(until.isoformat(), reason=f"daily_pnl_{stats.pnl_pct}")
        stats.kill_switch_active = True
        stats.kill_switch_expires = until
        notify_telegram_sync(
            telegram_bot_token,
            telegram_chat_id,
            f"KILL SWITCH: daily PnL {stats.pnl_pct}% — locked until {until.isoformat()}",
        )
        logger.error("Kill switch activated until {}", until)

    return stats

