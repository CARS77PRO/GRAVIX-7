"""Zero-API-key command parser so GRAVIX-7 works immediately after installation."""

from __future__ import annotations

import datetime
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class ParsedCommand:
    tool_name: Optional[str] = None
    arguments: Dict[str, Any] = field(default_factory=dict)
    reply: str = ""


def parse_offline_command(text: str) -> ParsedCommand:
    """Parse common natural desktop commands without needing an LLM or API key."""
    raw = text.strip()
    low = re.sub(r"^(hey\s+|ok\s+|okay\s+)?gravix[\s-]*7[\s,:-]*", "", raw, flags=re.IGNORECASE).strip()
    low_cmp = low.lower().strip(".!?")

    if not low_cmp:
        return ParsedCommand(reply="Online and listening. State your command.")

    # Conversational / identity.
    if low_cmp in {"hi", "hello", "hey", "greetings", "wake up"}:
        return ParsedCommand(reply="Greetings. GRAVIX-7 authorized systems are standing by.")
    if any(p in low_cmp for p in ("who are you", "what are you", "your name")):
        return ParsedCommand(
            reply=(
                "I am GRAVIX-7, your permission-gated AI voice and right-hand gesture assistant. "
                "I operate strictly within the controls you authorize."
            )
        )
    if any(p in low_cmp for p in ("what can you do", "help", "commands")):
        return ParsedCommand(
            reply=(
                "You can ask me to open apps, search Google or YouTube, adjust volume, "
                "check system status, take a screenshot, list files, save a note, or lock your screen. "
                "Connect a Gemini or OpenAI-compatible key in Settings for full AI reasoning."
            )
        )

    # Time & Date.
    if "time" in low_cmp and any(w in low_cmp for w in ("what", "tell", "current")):
        now = datetime.datetime.now().strftime("%I:%M %p")
        return ParsedCommand(reply=f"The current time is {now}.")
    if "date" in low_cmp and any(w in low_cmp for w in ("what", "tell", "today")):
        today = datetime.datetime.now().strftime("%A, %B %d, %Y")
        return ParsedCommand(reply=f"Today is {today}.")

    # System status.
    if any(p in low_cmp for p in ("system status", "status report", "battery", "cpu", "ram", "diagnostics")):
        return ParsedCommand(tool_name="get_system_status")

    # Screenshot.
    if "screenshot" in low_cmp or "capture screen" in low_cmp:
        return ParsedCommand(tool_name="take_screenshot")

    # Lock screen.
    if any(p in low_cmp for p in ("lock screen", "lock my pc", "lock my mac", "lock computer", "sleep display")):
        return ParsedCommand(tool_name="lock_screen")

    # Mute / unmute.
    if "unmute" in low_cmp:
        return ParsedCommand(tool_name="set_mute", arguments={"muted": False})
    if re.search(r"\bmute\b", low_cmp):
        return ParsedCommand(tool_name="set_mute", arguments={"muted": True})

    # Volume percentage.
    vol_match = re.search(r"volume\s+(?:to\s+|at\s+)?(\d{1,3})", low_cmp)
    if vol_match:
        level = max(0, min(100, int(vol_match.group(1))))
        return ParsedCommand(tool_name="set_volume", arguments={"level": level})

    # YouTube / GitHub / Google search.
    yt_match = re.match(r"^(?:search\s+)?youtube\s+(?:for\s+)?(.+)$", low, flags=re.IGNORECASE)
    if not yt_match:
        yt_match = re.match(r"^search\s+(.+?)\s+on\s+youtube$", low, flags=re.IGNORECASE)
    if yt_match:
        return ParsedCommand(
            tool_name="web_search",
            arguments={"query": yt_match.group(1).strip(), "engine": "youtube"},
        )

    gh_match = re.match(r"^(?:search\s+)?github\s+(?:for\s+)?(.+)$", low, flags=re.IGNORECASE)
    if gh_match:
        return ParsedCommand(
            tool_name="web_search",
            arguments={"query": gh_match.group(1).strip(), "engine": "github"},
        )

    search_match = re.match(r"^(?:search|google|look up)\s+(?:for\s+)?(.+)$", low, flags=re.IGNORECASE)
    if search_match:
        return ParsedCommand(
            tool_name="web_search",
            arguments={"query": search_match.group(1).strip(), "engine": "google"},
        )

    # Create a note.
    note_match = re.match(r"^(?:create|take|write|save)\s+(?:a\s+)?note(?:\s+saying|\s*[:,-])?\s+(.+)$", low, flags=re.IGNORECASE)
    if note_match:
        content = note_match.group(1).strip()
        title = " ".join(content.split()[:5]) or "Quick Note"
        return ParsedCommand(tool_name="create_note", arguments={"title": title, "content": content})

    # List files.
    files_match = re.search(r"(?:list|show)\s+(?:my\s+)?files\s*(?:in|on)?\s*(desktop|downloads|documents|pictures|home)?", low_cmp)
    if files_match:
        folder = files_match.group(1) or "desktop"
        return ParsedCommand(tool_name="list_files", arguments={"folder": folder})

    # Safe math expressions ("what is 7 x 7", "calculate 120 / 4").
    math_match = re.match(r"^(?:what(?:'s| is)|calculate|compute|solve)\s+([\d\s+\-*/xX×÷().^]+)$", low_cmp)
    if math_match:
        return ParsedCommand(tool_name="calculate_expression", arguments={"expression": math_match.group(1).strip()})

    # Active app.
    if any(p in low_cmp for p in ("active app", "what app is open", "current window", "frontmost app")):
        return ParsedCommand(tool_name="get_active_app")

    # Spotify / YouTube web music playback with animated AI cursor!
    music_match = re.match(
        r"^(?:open\s+(spotify|youtube)(?:\s+on\s+web)?\s+(?:and\s+)?play\s+|play\s+)(.+?)(?:\s+on\s+(spotify|youtube)(?:\s+on\s+web)?)?$",
        low,
        flags=re.IGNORECASE,
    )
    if music_match and (music_match.group(1) or music_match.group(3)):
        plat = (music_match.group(1) or music_match.group(3)).lower()
        song = music_match.group(2).strip().strip(".!?")
        if song.lower() in {"any song", "a song", "something", "music"}:
            song = "top hits"
        return ParsedCommand(tool_name="play_music_on_web", arguments={"query": song, "platform": plat})

    # iPhone Mirroring shortcut (macOS).
    if "iphone mirroring" in low_cmp or "mirror my phone" in low_cmp or "mirror iphone" in low_cmp:
        return ParsedCommand(tool_name="open_iphone_mirroring")

    # Paired phone / named device commands (strictly gated by 'devices' toggle!).
    phone_app_match = re.match(r"^(?:open|launch|send)\s+(.+?)\s+(?:on|to)\s+(?:my\s+)?(.+)$", low, flags=re.IGNORECASE)
    if phone_app_match:
        target = phone_app_match.group(1).strip().strip(".!?")
        dest = phone_app_match.group(2).strip().strip(".!?")
        if dest.lower() in {"phone", "iphone", "android"} or "iphone" in dest.lower() or "android" in dest.lower():
            dev_name = "" if dest.lower() in {"phone", "iphone", "android"} else dest
            if "." in target:
                return ParsedCommand(tool_name="open_url_on_phone", arguments={"url": target, "device_name": dev_name})
            return ParsedCommand(tool_name="open_app_on_phone", arguments={"app_name": target, "device_name": dev_name})
    if any(p in low_cmp for p in ("unlock my phone", "unlock phone", "wake my phone", "wake phone")):
        return ParsedCommand(tool_name="wake_or_lock_phone", arguments={"action": "wake"})
    if any(p in low_cmp for p in ("lock my phone", "lock phone")):
        return ParsedCommand(tool_name="wake_or_lock_phone", arguments={"action": "lock"})
    if any(p in low_cmp for p in ("list paired devices", "list my devices", "paired phones", "connected devices")):
        return ParsedCommand(tool_name="list_paired_devices")

    # Open URL/shortcut optionally in a specific browser ("open youtube on opera").
    site_browser_match = re.match(
        r"^(?:open|go to|visit|launch)\s+(\S+)\s+(?:on|in|with)\s+(.+)$",
        low,
        flags=re.IGNORECASE,
    )
    if site_browser_match:
        target = site_browser_match.group(1).strip().strip(".!?")
        browser = site_browser_match.group(2).strip().strip(".!?")
        known_sites = {"youtube", "gmail", "google", "github", "chatgpt", "reddit", "twitter", "x", "instagram", "netflix", "wikipedia"}
        if target.lower() in known_sites or "." in target:
            return ParsedCommand(tool_name="open_url", arguments={"url": target, "browser": browser})

    # Open URL, domain, or well-known web app shortcut.
    url_match = re.match(
        r"^(?:open|go to|visit)\s+(https?://\S+|\S+\.(?:com|org|net|io|dev|ai|edu|gov)(?:/\S*)?|youtube|gmail|github|chatgpt|reddit|netflix|instagram|wikipedia)$",
        low,
        flags=re.IGNORECASE,
    )
    if url_match:
        return ParsedCommand(tool_name="open_url", arguments={"url": url_match.group(1).strip()})

    # Open application.
    open_match = re.match(r"^(?:open|launch|start)\s+(.+)$", low, flags=re.IGNORECASE)
    if open_match:
        app = open_match.group(1).strip().strip(".!?")
        return ParsedCommand(tool_name="open_app", arguments={"app_name": app})

    # Explicit shell request (still strictly gated by 'shell' toggle + approval dialog).
    shell_match = re.match(r"^(?:run command|shell|exec)\s*[:,-]?\s+(.+)$", low, flags=re.IGNORECASE)
    if shell_match:
        return ParsedCommand(tool_name="run_shell_command", arguments={"command": shell_match.group(1).strip()})

    return ParsedCommand(
        reply=(
            "Offline mode did not recognize that command. Try 'open VS Code', 'system status', "
            "'set volume to 50', 'search YouTube for lo-fi', or add an AI API key in Settings."
        )
    )
