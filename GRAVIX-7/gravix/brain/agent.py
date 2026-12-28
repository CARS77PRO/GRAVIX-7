"""Conversational AI agent: streaming Gemini 3.x (auto-fallback + Vision + webpage reading), OpenAI/Ollama, Offline."""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from gravix.brain.offline_parser import parse_offline_command
from gravix.config import DEFAULT_GEMINI_MODEL, AppConfig, get_os_name
from gravix.tools.registry import ToolRegistry

# Fast, reliable Gemini models tried automatically if the chosen model 404s, 503s, or times out.
GEMINI_FALLBACK_CHAIN = (
    "gemini-3.1-flash-lite",
    "gemini-3.5-flash-lite",
    "gemini-flash-latest",
    "gemini-3.5-flash",
)

SYSTEM_PROMPT = f"""You are GRAVIX-7, a brilliant, warm, conversational AI assistant and gesture-controlled desktop copilot running on {get_os_name()}.
Talk to the user the way a world-class AI partner (like Gemini or ChatGPT) does—natural, sharp, helpful, insightful, and easy to read.

Conversation & Reasoning Rules:
- Answer questions thoroughly and thoughtfully! Use clear Markdown formatting (**bold** key points, bullet lists, short paragraphs, and ```code blocks``` when sharing code).
- When the user asks for advice, review, or analysis about a website (like "how to improve my website sales www.example.com"), DO NOT open browser tabs! Instead, silently call `fetch_webpage(url=...)` to read the real site and give tailored, specific, high-impact recommendations.
- ONLY call `open_url`, `open_app`, or `web_search` when the user EXPLICITLY asks to open, launch, visit, or search something on their computer.
- When opening a website in a specific browser (e.g. "open YouTube on Opera"), call `open_url(url="youtube", browser="Opera")`.
- When the user asks to open Spotify/YouTube on web and play a song (e.g. "open Spotify on web and play any song"), call `play_music_on_web(query=..., platform="spotify"|"youtube")` so GRAVIX-7's glowing colored cursor visibly glides over, searches, and plays it!
- For math calculations, call `calculate_expression` for guaranteed accuracy.
- Remember context from earlier messages naturally across the conversation.
- Respect user permissions strictly: if a tool is denied, acknowledge it calmly and name the toggle to enable.
- For phone commands (e.g. "open YouTube on my phone", "wake my phone"), ONLY use paired ADB device tools (`open_app_on_phone`, `open_url_on_phone`, `wake_or_lock_phone`, `list_paired_devices`). Be honest if a phone uses a PIN/Face/Fingerprint lock (never claim you can bypass it) or if iOS blocks remote app launching/unlocking.
- Never instruct the user to bypass security or OS privacy protections.
"""


def prepare_for_speech(markdown_text: str, max_chars: int = 340) -> str:
    """Convert rich Markdown AI output into crisp, natural spoken text for TTS."""
    txt = markdown_text.strip()
    if not txt:
        return ""

    # Replace fenced code blocks with a brief natural cue.
    has_code = "```" in txt
    txt = re.sub(r"```[\s\S]*?```", " I've shown the code in the chat. ", txt)
    # Remove inline backticks, markdown links -> label, raw URLs, headings, bold/italic, bullets.
    txt = re.sub(r"`([^`]+)`", r"\1", txt)
    txt = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", txt)
    txt = re.sub(r"https?://\S+", "", txt)
    txt = re.sub(r"^\s*#{1,6}\s+", "", txt, flags=re.MULTILINE)
    txt = re.sub(r"\*\*([^*]+)\*\*", r"\1", txt)
    txt = re.sub(r"\*([^*]+)\*", r"\1", txt)
    txt = re.sub(r"^\s*[-*•]\s+", "", txt, flags=re.MULTILINE)
    txt = re.sub(r"\s+", " ", txt).strip()

    if len(txt) <= max_chars:
        return txt

    # Split into natural sentences and speak the opening summary cleanly.
    sentences = re.split(r"(?<=[.!?])\s+", txt)
    spoken = ""
    for sent in sentences:
        if not sent:
            continue
        if len(spoken) + len(sent) + 1 > max_chars and spoken:
            break
        spoken = f"{spoken} {sent}".strip()
    if not spoken:
        spoken = txt[:max_chars].rsplit(" ", 1)[0] + "."
    if has_code and "code in the chat" not in spoken.lower():
        spoken += " The full code is in the chat panel."
    elif len(txt) > len(spoken) + 40:
        spoken += " The full details are in the chat panel."
    return spoken


def test_gemini_connection(api_key: str, model: str = DEFAULT_GEMINI_MODEL) -> tuple[bool, str]:
    """Quick live connectivity check used by Settings -> 'Test AI Brain'."""
    import time

    from google import genai  # type: ignore
    from google.genai import types  # type: ignore

    key = api_key.strip()
    if not key:
        return False, "API key is empty."

    client = genai.Client(api_key=key)
    candidates = [model.strip() or DEFAULT_GEMINI_MODEL]
    for fb in GEMINI_FALLBACK_CHAIN:
        if fb not in candidates:
            candidates.append(fb)

    last_err = ""
    for cand in candidates:
        t0 = time.monotonic()
        try:
            resp = client.models.generate_content(
                model=cand,
                contents="Reply with exactly: ONLINE",
                config=types.GenerateContentConfig(
                    temperature=0.0,
                    http_options=types.HttpOptions(timeout=15000),
                ),
            )
            dt = time.monotonic() - t0
            text = (getattr(resp, "text", None) or "ONLINE").strip()[:40]
            return True, f"Connected to {cand} in {dt:.2f}s ({text})"
        except Exception as exc:
            last_err = f"{cand}: {exc}"
            err_s = str(exc).lower()
            if "401" in err_s or "api_key_invalid" in err_s or "invalid api key" in err_s:
                return False, f"Invalid API key: {exc}"
    return False, f"All Gemini models failed. Last error: {last_err}"


class GravixAgent:
    def __init__(
        self,
        config: AppConfig,
        registry: ToolRegistry,
        abort_event: Optional[threading.Event] = None,
    ) -> None:
        self.config = config
        self.registry = registry
        self.abort_event = abort_event or registry.abort_event
        self._history: List[Dict[str, str]] = []

    def reset_history(self) -> None:
        self._history.clear()

    def _capture_vision_png(self) -> Optional[bytes]:
        if not self.config.consent_accepted or not self.config.capabilities.get("system", False):
            return None
        try:
            res = self.registry.execute("take_screenshot", {"filename": "_vision_context.png"})
            if res.ok and res.data.get("path"):
                p = Path(res.data["path"])
                if p.exists():
                    return p.read_bytes()
        except Exception:
            pass
        return None

    def respond(
        self,
        user_text: str,
        on_status: Optional[Callable[[str], None]] = None,
        on_stream: Optional[Callable[[str], None]] = None,
        vision_enabled: bool = False,
    ) -> str:
        """Process a user message, streaming partial text via `on_stream` when supported."""
        self.abort_event.clear()
        provider = self.config.effective_provider()

        if provider == "gemini":
            try:
                reply = self._run_gemini(
                    user_text,
                    on_status=on_status,
                    on_stream=on_stream,
                    vision_enabled=vision_enabled,
                )
                self._remember(user_text, reply)
                return reply
            except Exception as exc:
                self.registry.audit.record("ai_error", f"Gemini error: {str(exc)[:220]}", status="error")
                offline_reply = self._run_offline(user_text)
                short_err = str(exc).split("\n")[0][:140]
                return f"**AI notice:** {short_err}\n\n{offline_reply}"

        elif provider == "openai_compatible":
            try:
                reply = self._run_openai(user_text, on_status=on_status, on_stream=on_stream)
                self._remember(user_text, reply)
                return reply
            except Exception as exc:
                self.registry.audit.record("ai_error", f"OpenAI-compatible error: {str(exc)[:220]}", status="error")
                offline_reply = self._run_offline(user_text)
                short_err = str(exc).split("\n")[0][:140]
                return f"**AI notice:** {short_err}\n\n{offline_reply}"

        reply = self._run_offline(user_text)
        self._remember(user_text, reply)
        return reply

    def _remember(self, user_text: str, reply: str) -> None:
        self._history.append({"role": "user", "content": user_text})
        self._history.append({"role": "assistant", "content": reply})
        if len(self._history) > 30:
            self._history = self._history[-30:]

    def _run_offline(self, user_text: str) -> str:
        parsed = parse_offline_command(user_text)
        if parsed.tool_name:
            result = self.registry.execute(parsed.tool_name, parsed.arguments)
            return result.message
        return parsed.reply

    def _gemini_candidates(self) -> List[str]:
        preferred = self.config.brain.gemini_model.strip() or DEFAULT_GEMINI_MODEL
        candidates = [preferred]
        for fb in GEMINI_FALLBACK_CHAIN:
            if fb not in candidates:
                candidates.append(fb)
        return candidates

    def _run_gemini(
        self,
        user_text: str,
        on_status: Optional[Callable[[str], None]] = None,
        on_stream: Optional[Callable[[str], None]] = None,
        vision_enabled: bool = False,
    ) -> str:
        from google import genai  # type: ignore
        from google.genai import types  # type: ignore

        client = genai.Client(api_key=self.config.brain.gemini_api_key.strip())
        declarations = [
            types.FunctionDeclaration(
                name=spec.name,
                description=f"[{spec.capability}, risk={spec.risk}] {spec.description}",
                parameters=spec.parameters,
            )
            for spec in self.registry.list_tools()
        ]
        tool = types.Tool(function_declarations=declarations)

        contents: List[Any] = []
        for turn in self._history[-20:]:
            role = "user" if turn["role"] == "user" else "model"
            contents.append(types.Content(role=role, parts=[types.Part(text=turn["content"])]))

        user_parts: List[Any] = [types.Part(text=user_text)]
        if vision_enabled:
            if on_status:
                on_status("Capturing vision…")
            img_bytes = self._capture_vision_png()
            if img_bytes:
                user_parts.append(types.Part.from_bytes(data=img_bytes, mime_type="image/png"))
                user_parts.append(types.Part(text="(Attached: current desktop screenshot for visual context.)"))
        contents.append(types.Content(role="user", parts=user_parts))

        for _ in range(6):
            if self.abort_event.is_set():
                return "Operation aborted."

            resp_parts_text: List[str] = []
            function_calls: List[Any] = []
            model_content_parts: List[Any] = []

            last_exc: Exception | None = None
            succeeded = False
            for idx, model_name in enumerate(self._gemini_candidates()):
                if self.abort_event.is_set():
                    return "Operation aborted."
                resp_parts_text.clear()
                function_calls.clear()
                model_content_parts.clear()
                try:
                    if on_status:
                        on_status(f"Thinking ({model_name})…" if idx == 0 else f"Switching to {model_name}…")

                    stream = client.models.generate_content_stream(
                        model=model_name,
                        contents=contents,
                        config=types.GenerateContentConfig(
                            system_instruction=SYSTEM_PROMPT,
                            tools=[tool],
                            temperature=0.55,
                            http_options=types.HttpOptions(timeout=25000),
                        ),
                    )
                    accumulated = ""
                    for chunk in stream:
                        if self.abort_event.is_set():
                            return (accumulated or "Operation aborted.").strip()
                        cands = getattr(chunk, "candidates", None) or []
                        if cands and cands[0].content and cands[0].content.parts:
                            for part in cands[0].content.parts:
                                model_content_parts.append(part)
                                if getattr(part, "function_call", None):
                                    function_calls.append(part.function_call)
                                elif getattr(part, "text", None):
                                    piece = part.text
                                    resp_parts_text.append(piece)
                                    accumulated += piece
                                    if on_stream and not function_calls:
                                        on_stream(accumulated)

                    if model_name != self.config.brain.gemini_model:
                        self.registry.audit.record(
                            "ai_fallback",
                            f"Switched active Gemini model from {self.config.brain.gemini_model} -> {model_name}",
                            status="info",
                        )
                        self.config.brain.gemini_model = model_name
                        self.config.save()
                    succeeded = True
                    break
                except Exception as exc:
                    last_exc = exc
                    err_s = str(exc).lower()
                    if "401" in err_s or "api_key_invalid" in err_s or "invalid api key" in err_s:
                        raise
                    self.registry.audit.record(
                        "ai_retry",
                        f"Model {model_name} failed ({str(exc)[:110]}), trying next…",
                        status="denied",
                    )

            if not succeeded:
                if last_exc:
                    raise last_exc
                raise RuntimeError("No Gemini model available.")

            if not function_calls:
                final = "".join(resp_parts_text).strip()
                return final or "Done."

            # Append model tool-call turn and execute each requested tool safely.
            contents.append(types.Content(role="model", parts=model_content_parts))
            fn_parts = []
            for call in function_calls:
                if self.abort_event.is_set():
                    return "Operation aborted."
                name = call.name
                args = dict(call.args or {})
                if on_status:
                    on_status(f"Using: {name}…")
                result = self.registry.execute(name, args)
                fn_parts.append(
                    types.Part.from_function_response(
                        name=name,
                        response={"ok": result.ok, "denied": result.denied, "message": result.message, "data": result.data},
                    )
                )
            contents.append(types.Content(role="user", parts=fn_parts))

        return "Completed maximum tool steps for this request."

    def _run_openai(
        self,
        user_text: str,
        on_status: Optional[Callable[[str], None]] = None,
        on_stream: Optional[Callable[[str], None]] = None,
    ) -> str:
        from openai import OpenAI  # type: ignore

        api_key = self.config.brain.openai_api_key.strip() or "ollama"
        base_url = self.config.brain.openai_base_url.strip() or "https://api.openai.com/v1"
        model = self.config.brain.openai_model.strip() or "gpt-4o-mini"

        client = OpenAI(api_key=api_key, base_url=base_url)
        tools = self.registry.openai_tool_schemas()

        messages: List[Dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}]
        messages.extend(self._history[-20:])
        messages.append({"role": "user", "content": user_text})

        for _ in range(6):
            if self.abort_event.is_set():
                return "Operation aborted."
            if on_status:
                on_status(f"Thinking ({model})…")
            resp = client.chat.completions.create(
                model=model,
                messages=messages,
                tools=tools,
                tool_choice="auto",
                temperature=0.55,
            )
            msg = resp.choices[0].message
            tool_calls = msg.tool_calls or []
            if not tool_calls:
                text = (msg.content or "Done.").strip()
                if on_stream:
                    on_stream(text)
                return text

            messages.append({
                "role": "assistant",
                "content": msg.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                    }
                    for tc in tool_calls
                ],
            })
            for tc in tool_calls:
                if self.abort_event.is_set():
                    return "Operation aborted."
                try:
                    args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    args = {}
                if on_status:
                    on_status(f"Using: {tc.function.name}…")
                result = self.registry.execute(tc.function.name, args)
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": json.dumps(
                        {"ok": result.ok, "denied": result.denied, "message": result.message, "data": result.data},
                        ensure_ascii=False,
                    ),
                })

        return "Completed maximum tool steps for this request."
