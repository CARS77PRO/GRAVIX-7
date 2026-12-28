"""Tool registry enforcing consent, capability toggles, confirmation, and audit logs."""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from gravix.config import ALWAYS_CONFIRM_TOOLS, AppConfig
from gravix.logger import AuditLogger

ConfirmCallback = Callable[[str, str, Dict[str, Any], str], bool]


@dataclass
class ToolResult:
    ok: bool
    message: str
    data: Dict[str, Any] = field(default_factory=dict)
    denied: bool = False


@dataclass
class ToolSpec:
    name: str
    description: str
    capability: str  # 'apps' | 'web' | 'system' | 'files' | 'gui' | 'shell'
    risk: str        # 'low' | 'medium' | 'high' | 'critical'
    parameters: Dict[str, Any]  # JSON Schema object
    handler: Callable[..., ToolResult]


class ToolRegistry:
    """Central gatekeeper for every action GRAVIX-7 can perform on the user's computer."""

    def __init__(
        self,
        config: AppConfig,
        audit_logger: AuditLogger,
        confirm_callback: Optional[ConfirmCallback] = None,
        abort_event: Optional[threading.Event] = None,
    ) -> None:
        self.config = config
        self.audit = audit_logger
        self.confirm_callback = confirm_callback
        self.abort_event = abort_event or threading.Event()
        self._tools: Dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        self._tools[spec.name] = spec

    def list_tools(self) -> List[ToolSpec]:
        return list(self._tools.values())

    def get(self, name: str) -> Optional[ToolSpec]:
        return self._tools.get(name)

    def openai_tool_schemas(self) -> List[Dict[str, Any]]:
        """Export OpenAI-compatible function calling definitions."""
        schemas = []
        for spec in self._tools.values():
            schemas.append({
                "type": "function",
                "function": {
                    "name": spec.name,
                    "description": f"[{spec.capability}, risk={spec.risk}] {spec.description}",
                    "parameters": spec.parameters,
                },
            })
        return schemas

    def execute(self, name: str, arguments: Dict[str, Any] | None = None) -> ToolResult:
        args = dict(arguments or {})

        if self.abort_event.is_set():
            self.audit.record("tool_aborted", f"Aborted {name} due to emergency stop", status="denied")
            return ToolResult(ok=False, message="Action aborted by emergency stop.", denied=True)

        spec = self._tools.get(name)
        if not spec:
            self.audit.record("tool_missing", f"Unknown tool requested: {name}", status="error")
            return ToolResult(ok=False, message=f"Unknown tool: {name}")

        # Gate 1: Explicit first-run consent required before any PC/Mac control.
        if not self.config.consent_accepted:
            msg = "Please review and accept GRAVIX-7's permissions before controlling this computer."
            self.audit.record("permission_denied", f"{name} blocked (consent not accepted)", status="denied")
            return ToolResult(ok=False, message=msg, denied=True)

        # Gate 2: Capability toggle must be turned ON.
        if not self.config.capabilities.get(spec.capability, False):
            msg = (
                f"Blocked '{name}' because the '{spec.capability}' permission is OFF. "
                "Enable it in the Permissions panel if you want to allow this."
            )
            self.audit.record(
                "permission_denied",
                f"{name} blocked (capability '{spec.capability}' disabled)",
                status="denied",
                details={"args": args},
            )
            return ToolResult(ok=False, message=msg, denied=True)

        # Gate 3: Interactive confirmation for sensitive/critical actions.
        needs_confirm = (
            name in ALWAYS_CONFIRM_TOOLS
            or (self.config.confirm_sensitive_actions and spec.risk in {"high", "critical"})
        )
        if needs_confirm:
            if self.confirm_callback is None:
                msg = f"Confirmation required for '{name}', but no approval prompt is available."
                self.audit.record("confirmation_denied", msg, status="denied", details={"args": args})
                return ToolResult(ok=False, message=msg, denied=True)

            approved = bool(self.confirm_callback(name, spec.description, args, spec.risk))
            if not approved:
                msg = f"Permission denied by user for '{name}'."
                self.audit.record("confirmation_denied", msg, status="denied", details={"args": args})
                return ToolResult(ok=False, message=msg, denied=True)

        # Execute tool safely and log outcome.
        try:
            result = spec.handler(**args)
        except TypeError as exc:
            result = ToolResult(ok=False, message=f"Invalid arguments for '{name}': {exc}")
        except Exception as exc:
            result = ToolResult(ok=False, message=f"Failed to execute '{name}': {exc}")

        self.audit.record(
            "tool_executed",
            f"{name}({json.dumps(args, ensure_ascii=False)[:140]}) -> {result.message[:160]}",
            status="ok" if result.ok else "error",
        )
        return result
