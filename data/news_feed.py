from __future__ import annotations

import csv
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from loguru import logger


def _parse_iso_utc(s: str) -> datetime:
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


@dataclass
class NewsWindow:
    start_utc: datetime
    end_utc: datetime
    symbol_tag: str | None = None
    label: str = ""


def _parse_windows_csv(path: Path) -> list[NewsWindow]:
    rows: list[NewsWindow] = []
    if not path.exists():
        logger.warning("News CSV not found at {}", path)
        return rows
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            try:
                rows.append(
                    NewsWindow(
                        start_utc=_parse_iso_utc(r["start_utc"]),
                        end_utc=_parse_iso_utc(r["end_utc"]),
                        symbol_tag=r.get("symbol_tag") or None,
                        label=r.get("label", ""),
                    )
                )
            except Exception as e:  # noqa: BLE001
                logger.warning("Skipping bad news row {}: {}", r, e)
    return rows


def _symbol_tags_for_pair(symbol: str) -> set[str]:
    s = symbol.upper().replace("/", "").replace("_", "")
    tags: set[str] = {s}
    if len(s) >= 6:
        tags.add(s[:3])
        tags.add(s[3:6])
    return tags


def check_news_window(
    *,
    symbol: str,
    ts: datetime,
    mode: str,
    manual_csv: Path | None,
    http_url: str,
    headers_json: str,
) -> tuple[bool, str | None]:
    """Return (safe_to_trade, block_reason). safe_to_trade False means Gate 1 blocks."""
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    ts = ts.astimezone(timezone.utc)

    if mode == "mock":
        return True, None

    windows: list[NewsWindow] = []
    if mode == "manual" and manual_csv:
        windows = _parse_windows_csv(manual_csv)
    elif mode == "http" and http_url:
        try:
            headers = json.loads(headers_json or "{}")
            with httpx.Client(timeout=15.0) as client:
                r = client.get(http_url, headers=headers)
                r.raise_for_status()
                data = r.json()
            for item in data:
                windows.append(
                    NewsWindow(
                        start_utc=_parse_iso_utc(item["start_utc"]),
                        end_utc=_parse_iso_utc(item["end_utc"]),
                        symbol_tag=item.get("symbol_tag"),
                        label=str(item.get("label", "")),
                    )
                )
        except Exception as e:  # noqa: BLE001
            logger.warning("HTTP news feed failed; allowing trade: {}", e)
            return True, None

    sym_tags = _symbol_tags_for_pair(symbol)
    horizon = ts + timedelta(minutes=30)
    for w in windows:
        if w.start_utc <= horizon and w.end_utc >= ts:
            if w.symbol_tag and w.symbol_tag.upper() not in sym_tags and w.symbol_tag.upper() != symbol.upper():
                continue
            return False, f"HIGH_IMPACT_WINDOW: {w.label or 'blocked'}"

    return True, None
