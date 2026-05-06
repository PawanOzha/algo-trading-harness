from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


@dataclass
class ActiveKillState:
    expires_iso: str
    reason: str = ""


class KillSwitchStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> ActiveKillState | None:
        if not self.path.exists():
            return None
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if not raw.get("active"):
                return None
            exp = raw.get("expires_iso")
            if not exp:
                return None
            return ActiveKillState(expires_iso=str(exp), reason=str(raw.get("reason", "")))
        except Exception:
            return None

    def save(self, expires_iso: str, reason: str = "") -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"active": True, "expires_iso": expires_iso, "reason": reason}
        self.path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def clear(self) -> None:
        if self.path.exists():
            self.path.unlink()


def startup_kill_blocked(store: KillSwitchStore, now: datetime) -> str | None:
    state = store.load()
    if not state:
        return None
    exp = datetime.fromisoformat(state.expires_iso.replace("Z", "+00:00"))
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    now_utc = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
    now_utc = now_utc.astimezone(timezone.utc)
    exp = exp.astimezone(timezone.utc)
    if now_utc < exp:
        return f"Kill switch active until {exp.isoformat()} ({state.reason})"
    store.clear()
    return None
