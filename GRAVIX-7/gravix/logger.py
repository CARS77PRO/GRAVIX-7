"""Thread-safe audit logger for commands, permissions, and tool actions."""

from __future__ import annotations

import json
import threading
from collections import deque
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Deque, Dict, List, Optional

from gravix.config import get_audit_log_path


@dataclass
class AuditEntry:
    timestamp: str
    event: str
    summary: str
    status: str = "ok"  # 'ok' | 'denied' | 'error' | 'info'
    details: Dict[str, Any] | None = None


class AuditLogger:
    def __init__(self, log_path: Path | None = None, max_memory: int = 250) -> None:
        self._path = log_path or get_audit_log_path()
        self._lock = threading.Lock()
        self._entries: Deque[AuditEntry] = deque(maxlen=max_memory)
        self._listeners: List[Callable[[AuditEntry], None]] = []

    def add_listener(self, callback: Callable[[AuditEntry], None]) -> None:
        with self._lock:
            self._listeners.append(callback)

    def record(
        self,
        event: str,
        summary: str,
        status: str = "ok",
        details: Optional[Dict[str, Any]] = None,
    ) -> AuditEntry:
        entry = AuditEntry(
            timestamp=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            event=event,
            summary=summary,
            status=status,
            details=details or {},
        )
        with self._lock:
            self._entries.append(entry)
            listeners = list(self._listeners)
            try:
                self._path.parent.mkdir(parents=True, exist_ok=True)
                with self._path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(asdict(entry), ensure_ascii=False) + "\n")
            except OSError:
                pass

        for cb in listeners:
            try:
                cb(entry)
            except Exception:
                pass
        return entry

    def recent(self, limit: int = 50) -> List[AuditEntry]:
        with self._lock:
            items = list(self._entries)
        return items[-limit:]
