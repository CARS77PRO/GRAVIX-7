"""Cross-platform macOS and Windows desktop control tools."""

from __future__ import annotations

import ast
import datetime
import ipaddress
import math
import operator
import os
import re
import shutil
import socket
import subprocess
import time
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path
from typing import Callable, Dict, Optional

from gravix.config import get_os_name, get_screenshots_dir
from gravix.tools.registry import ToolRegistry, ToolResult, ToolSpec

# Optional visual AI cursor & live config hooks
_CURSOR_NOTIFIER: Optional[Callable[[int, int, str, bool], None]] = None
_GUI_ALLOWED_CHECK: Optional[Callable[[], bool]] = None
_CONFIG_GETTER: Optional[Callable[[], object]] = None


def set_cursor_notifier(cb: Optional[Callable[[int, int, str, bool], None]]) -> None:
    """Register the floating colored GRAVIX-7 AI cursor overlay callback."""
    global _CURSOR_NOTIFIER
    _CURSOR_NOTIFIER = cb


def set_gui_allowed_check(cb: Optional[Callable[[], bool]]) -> None:
    """Register live permission check so compound tools only click when GUI/Pilot is ON."""
    global _GUI_ALLOWED_CHECK
    _GUI_ALLOWED_CHECK = cb


def set_config_getter(cb: Optional[Callable[[], object]]) -> None:
    """Register live AppConfig accessor for Vision-guided cursor targeting."""
    global _CONFIG_GETTER
    _CONFIG_GETTER = cb


def _can_gui_act() -> bool:
    if _GUI_ALLOWED_CHECK is None:
        return False
    try:
        return bool(_GUI_ALLOWED_CHECK())
    except Exception:
        return False


def _capture_screen_png_bytes() -> Optional[bytes]:
    """Quick in-memory PNG screenshot for Gemini Vision element targeting."""
    try:
        import mss  # type: ignore
        import mss.tools  # type: ignore

        with mss.mss() as sct:
            mon = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
            raw = sct.grab(mon)
            return mss.tools.to_png(raw.rgb, raw.size)
    except Exception:
        pass
    if get_os_name() == "macos" and shutil.which("screencapture"):
        import tempfile

        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
            tmp_p = Path(tf.name)
        try:
            proc = subprocess.run(["screencapture", "-x", str(tmp_p)], capture_output=True, check=False)
            if proc.returncode == 0 and tmp_p.exists() and tmp_p.stat().st_size > 1000:
                return tmp_p.read_bytes()
        finally:
            try:
                tmp_p.unlink(missing_ok=True)
            except OSError:
                pass
    return None


_BUNDLE_TO_APP_NAME: Dict[str, str] = {
    "com.operasoftware.operagx": "Opera GX",
    "com.operasoftware.opera": "Opera",
    "com.google.chrome": "Google Chrome",
    "com.apple.safari": "Safari",
    "com.brave.browser": "Brave Browser",
    "org.mozilla.firefox": "Firefox",
    "company.thebrowser.browser": "Arc",
    "com.microsoft.edgemac": "Microsoft Edge",
}


def _win_no_window_flags() -> int:
    """Prevent flashing black CMD/PowerShell windows on Windows."""
    if get_os_name() == "windows":
        return int(getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000))
    return 0


def _detect_default_browser_info() -> tuple[str, str]:
    """Return (app_name, bundle_id) for the user's REAL system default browser on macOS & Windows."""
    os_name = get_os_name()
    if os_name == "macos":
        try:
            import plistlib

            plist_path = Path.home() / "Library" / "Preferences" / "com.apple.LaunchServices" / "com.apple.launchservices.secure.plist"
            if plist_path.exists():
                data = plistlib.loads(plist_path.read_bytes())
                for handler in data.get("LSHandlers", []):
                    if handler.get("LSHandlerURLScheme") == "https":
                        bid = str(handler.get("LSHandlerRoleAll") or "").strip()
                        if bid:
                            app_name = _BUNDLE_TO_APP_NAME.get(bid.lower(), "")
                            if not app_name:
                                proc = subprocess.run(
                                    ["mdfind", f'kMDItemCFBundleIdentifier == "{bid}"'],
                                    capture_output=True,
                                    text=True,
                                    check=False,
                                )
                                lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip().endswith(".app")]
                                if lines:
                                    app_name = Path(lines[0]).stem
                            return (app_name or "Safari"), bid
        except Exception:
            pass
        for app in ("Opera GX", "Opera", "Google Chrome", "Brave Browser", "Arc", "Firefox", "Safari"):
            if Path(f"/Applications/{app}.app").exists() or Path(f"/System/Applications/{app}.app").exists():
                return app, ""
        return "Safari", "com.apple.Safari"

    if os_name == "windows":
        try:
            import winreg  # type: ignore

            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice",
            ) as key:
                prog_id = str(winreg.QueryValueEx(key, "ProgId")[0]).lower()
            if "operagx" in prog_id:
                return "Opera GX", prog_id
            if "opera" in prog_id:
                return "Opera", prog_id
            if "chrome" in prog_id:
                return "Google Chrome", prog_id
            if "brave" in prog_id:
                return "Brave", prog_id
            if "firefox" in prog_id:
                return "Firefox", prog_id
            if "msedge" in prog_id or "edge" in prog_id:
                return "Microsoft Edge", prog_id
        except Exception:
            pass
        return "Default Browser", ""
    return "default", ""


def _detect_default_browser_name() -> str:
    return _detect_default_browser_info()[0]


def _screen_size() -> tuple[int, int]:
    try:
        import pyautogui  # type: ignore

        sw, sh = pyautogui.size()
        if sw > 0 and sh > 0:
            return int(sw), int(sh)
    except Exception:
        pass
    return 1440, 900


def _show_ai_cursor(x: int, y: int, label: str, click_ripple: bool = False) -> None:
    if _CURSOR_NOTIFIER is not None:
        try:
            _CURSOR_NOTIFIER(int(x), int(y), label, bool(click_ripple))
        except Exception:
            pass


def _glide_real_cursor(
    x: int,
    y: int,
    label: str,
    click: bool = False,
    button: str = "left",
    duration: float = 0.95,
) -> None:
    """Glide GRAVIX-7's INDEPENDENT virtual cursor WITHOUT dragging the user's physical mouse!

    When clicking, restores the user's physical pointer position instantly (<1ms)
    so their own mouse stays completely free wherever they left it.
    """
    _show_ai_cursor(x, y, label, click_ripple=False)
    time.sleep(max(0.25, duration))
    if click:
        _show_ai_cursor(x, y, label, click_ripple=True)
        try:
            import pyautogui  # type: ignore

            pyautogui.FAILSAFE = True
            prev_x, prev_y = pyautogui.position()
            old_pause = pyautogui.PAUSE
            pyautogui.PAUSE = 0.0
            try:
                pyautogui.click(
                    x=int(x),
                    y=int(y),
                    button=button if button in {"left", "right", "middle"} else "left",
                )
                # Instantly snap the user's real cursor back so GRAVIX-7 never steals it!
                pyautogui.moveTo(int(prev_x), int(prev_y), duration=0.0)
            finally:
                pyautogui.PAUSE = old_pause
        except Exception:
            pass
        time.sleep(0.25)

# Friendly app name mapping for macOS and Windows.
APP_ALIASES: Dict[str, Dict[str, str]] = {
    "vscode": {"macos": "Visual Studio Code", "windows": "code", "linux": "code"},
    "vs code": {"macos": "Visual Studio Code", "windows": "code", "linux": "code"},
    "code": {"macos": "Visual Studio Code", "windows": "code", "linux": "code"},
    "chrome": {"macos": "Google Chrome", "windows": "chrome", "linux": "google-chrome"},
    "google chrome": {"macos": "Google Chrome", "windows": "chrome", "linux": "google-chrome"},
    "opera": {"macos": "Opera", "windows": "opera", "linux": "opera"},
    "opera gx": {"macos": "Opera GX", "windows": "opera", "linux": "opera"},
    "brave": {"macos": "Brave Browser", "windows": "brave", "linux": "brave-browser"},
    "safari": {"macos": "Safari", "windows": "msedge", "linux": "firefox"},
    "edge": {"macos": "Microsoft Edge", "windows": "msedge", "linux": "microsoft-edge"},
    "firefox": {"macos": "Firefox", "windows": "firefox", "linux": "firefox"},
    "discord": {"macos": "Discord", "windows": "discord", "linux": "discord"},
    "slack": {"macos": "Slack", "windows": "slack", "linux": "slack"},
    "telegram": {"macos": "Telegram", "windows": "telegram", "linux": "telegram-desktop"},
    "whatsapp": {"macos": "WhatsApp", "windows": "whatsapp", "linux": "whatsapp"},
    "finder": {"macos": "Finder", "windows": "explorer", "linux": "nautilus"},
    "explorer": {"macos": "Finder", "windows": "explorer", "linux": "nautilus"},
    "files": {"macos": "Finder", "windows": "explorer", "linux": "nautilus"},
    "terminal": {"macos": "Terminal", "windows": "wt", "linux": "x-terminal-emulator"},
    "notes": {"macos": "Notes", "windows": "notepad", "linux": "gedit"},
    "notepad": {"macos": "Notes", "windows": "notepad", "linux": "gedit"},
    "calculator": {"macos": "Calculator", "windows": "calc", "linux": "gnome-calculator"},
    "spotify": {"macos": "Spotify", "windows": "spotify", "linux": "spotify"},
    "settings": {"macos": "System Settings", "windows": "ms-settings:", "linux": "gnome-control-center"},
}

SITE_SHORTCUTS: Dict[str, str] = {
    "youtube": "https://www.youtube.com",
    "gmail": "https://mail.google.com",
    "google": "https://www.google.com",
    "github": "https://github.com",
    "chatgpt": "https://chatgpt.com",
    "reddit": "https://www.reddit.com",
    "twitter": "https://x.com",
    "x": "https://x.com",
    "instagram": "https://www.instagram.com",
    "netflix": "https://www.netflix.com",
    "wikipedia": "https://www.wikipedia.org",
}

SAFE_FOLDER_ALIASES: Dict[str, Path] = {
    "home": Path.home(),
    "desktop": Path.home() / "Desktop",
    "downloads": Path.home() / "Downloads",
    "documents": Path.home() / "Documents",
    "pictures": Path.home() / "Pictures",
}


def _resolve_safe_folder(folder: str) -> Path:
    key = (folder or "desktop").strip().lower()
    if key in SAFE_FOLDER_ALIASES:
        return SAFE_FOLDER_ALIASES[key]
    candidate = Path(folder).expanduser().resolve()
    home = Path.home().resolve()
    # Keep directory browsing inside the user's home folder by default.
    if home == candidate or home in candidate.parents:
        return candidate
    raise ValueError("For safety, folder access is limited to your home directory.")


def open_app(app_name: str) -> ToolResult:
    cleaned = app_name.strip()
    if not cleaned:
        return ToolResult(ok=False, message="No application name provided.")
    os_name = get_os_name()
    target = APP_ALIASES.get(cleaned.lower(), {}).get(os_name, cleaned)
    sw, sh = _screen_size()
    _show_ai_cursor(int(sw * 0.50), int(sh * 0.90), f"Opening {target}…", click_ripple=True)

    try:
        if os_name == "macos":
            proc = subprocess.run(["open", "-a", target], capture_output=True, text=True, check=False)
            if proc.returncode == 0:
                return ToolResult(ok=True, message=f"Opened {target}.")
            # Try opening via CLI if it exists (e.g., 'code').
            if shutil.which(target):
                subprocess.Popen([target])
                return ToolResult(ok=True, message=f"Launched {target}.")
            return ToolResult(ok=False, message=f"Could not find app '{target}' on macOS.")

        if os_name == "windows":
            if target.startswith("ms-"):
                os.startfile(target)  # type: ignore[attr-defined]
                return ToolResult(ok=True, message=f"Opened {cleaned}.")
            try:
                os.startfile(target)  # type: ignore[attr-defined]
                return ToolResult(ok=True, message=f"Opened {target}.")
            except OSError:
                subprocess.Popen(["cmd", "/c", "start", "", target], shell=False)
                return ToolResult(ok=True, message=f"Attempted to open {target}.")

        if shutil.which(target):
            subprocess.Popen([target])
            return ToolResult(ok=True, message=f"Launched {target}.")
        return ToolResult(ok=False, message=f"Could not find app '{target}'.")
    except Exception as exc:
        return ToolResult(ok=False, message=f"Failed to open {target}: {exc}")


def open_url(url: str, browser: str = "") -> ToolResult:
    raw = url.strip()
    if not raw:
        return ToolResult(ok=False, message="No URL provided.")
    low_raw = raw.lower()
    if low_raw in SITE_SHORTCUTS:
        raw = SITE_SHORTCUTS[low_raw]
    elif not re.match(r"^https?://", raw, flags=re.IGNORECASE):
        raw = "https://" + raw
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return ToolResult(ok=False, message="Only valid http:// or https:// URLs are allowed.")

    os_name = get_os_name()
    b_name = browser.strip()
    if b_name:
        target = APP_ALIASES.get(b_name.lower(), {}).get(os_name, b_name)
        try:
            if os_name == "macos":
                proc = subprocess.run(["open", "-a", target, raw], capture_output=True, text=True, check=False)
                if proc.returncode == 0:
                    return ToolResult(ok=True, message=f"Opened {raw} in {target}.")
                return ToolResult(ok=False, message=f"Could not open {raw} in '{target}'.")
            if os_name == "windows":
                subprocess.Popen(["cmd", "/c", "start", "", target, raw], shell=False)
                return ToolResult(ok=True, message=f"Opened {raw} in {target}.")
        except Exception as exc:
            return ToolResult(ok=False, message=f"Failed to launch {target}: {exc}")

    sw, sh = _screen_size()
    _show_ai_cursor(int(sw * 0.52), int(sh * 0.14), f"Opening {parsed.netloc}…", click_ripple=True)
    webbrowser.open(raw)
    return ToolResult(ok=True, message=f"Opened {raw}.")


def web_search(query: str, engine: str = "google", browser: str = "") -> ToolResult:
    q = query.strip()
    if not q:
        return ToolResult(ok=False, message="Search query is empty.")
    encoded = urllib.parse.quote_plus(q)
    eng = engine.strip().lower()
    if eng == "youtube":
        url = f"https://www.youtube.com/results?search_query={encoded}"
    elif eng == "github":
        url = f"https://github.com/search?q={encoded}"
    elif eng == "duckduckgo":
        url = f"https://duckduckgo.com/?q={encoded}"
    else:
        url = f"https://www.google.com/search?q={encoded}"
    return open_url(url, browser=browser)


_SAFE_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


def _safe_eval(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _safe_eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_OPS:
        return _SAFE_OPS[type(node.op)](_safe_eval(node.left), _safe_eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_OPS:
        return _SAFE_OPS[type(node.op)](_safe_eval(node.operand))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        fn_name = node.func.id
        if fn_name in {"sqrt", "sin", "cos", "tan", "log", "log10", "abs", "round"}:
            args = [_safe_eval(a) for a in node.args]
            if fn_name == "abs":
                return abs(args[0])
            if fn_name == "round":
                return round(args[0])
            return float(getattr(math, fn_name)(*args))
    raise ValueError("Unsupported mathematical expression.")


def calculate_expression(expression: str) -> ToolResult:
    cleaned = expression.strip().replace("×", "*").replace("÷", "/").replace("^", "**")
    cleaned = re.sub(r"(?<=\d)\s*[xX]\s*(?=\d)", "*", cleaned)
    try:
        tree = ast.parse(cleaned, mode="eval")
        val = _safe_eval(tree)
        formatted = str(int(val)) if abs(val - int(val)) < 1e-9 else f"{val:.4f}".rstrip("0").rstrip(".")
        return ToolResult(ok=True, message=f"{expression.strip()} = {formatted}", data={"result": val})
    except Exception as exc:
        return ToolResult(ok=False, message=f"Could not calculate '{expression}': {exc}")


def _is_public_host(hostname: str) -> bool:
    """Reject loopback, link-local, and private IP targets to prevent SSRF."""
    try:
        infos = socket.getaddrinfo(hostname, None)
    except socket.gaierror:
        return False
    for info in infos:
        ip_str = info[4][0]
        try:
            addr = ipaddress.ip_address(ip_str)
            if addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_reserved or addr.is_multicast:
                return False
        except ValueError:
            return False
    return True


def fetch_webpage(url: str) -> ToolResult:
    """Fetch a public webpage in the background and extract clean readable text (no browser pop-up)."""
    raw = url.strip()
    if not raw:
        return ToolResult(ok=False, message="No URL provided.")
    low_raw = raw.lower()
    if low_raw in SITE_SHORTCUTS:
        raw = SITE_SHORTCUTS[low_raw]
    elif not re.match(r"^https?://", raw, flags=re.IGNORECASE):
        raw = "https://" + raw
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return ToolResult(ok=False, message="Only valid http:// or https:// URLs can be fetched.")
    hostname = parsed.hostname or ""
    if not _is_public_host(hostname):
        return ToolResult(ok=False, message="For safety, local or private network URLs cannot be fetched.")

    try:
        req = urllib.request.Request(
            raw,
            headers={"User-Agent": "Mozilla/5.0 (GravixAssistant/0.6; +https://github.com)"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if "text" not in ctype and "html" not in ctype and "json" not in ctype:
                return ToolResult(ok=False, message=f"Unsupported content type: {ctype}")
            body = resp.read(250_000).decode("utf-8", errors="ignore")
    except Exception as exc:
        return ToolResult(ok=False, message=f"Could not fetch {raw}: {exc}")

    try:
        from bs4 import BeautifulSoup  # type: ignore

        soup = BeautifulSoup(body, "html.parser")
        for tag in soup(["script", "style", "noscript", "svg", "iframe"]):
            tag.decompose()
        title = (soup.title.string.strip() if soup.title and soup.title.string else "")[:160]
        meta_desc = ""
        m = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
        if m and m.get("content"):
            meta_desc = str(m["content"]).strip()[:260]
        headings = [
            " ".join(h.get_text(" ", strip=True).split())
            for h in soup.find_all(["h1", "h2", "h3"])
        ]
        headings = [h for h in headings if h][:12]
        text = " ".join(soup.get_text(" ", strip=True).split())[:3500]
        summary_data = {
            "url": raw,
            "title": title,
            "description": meta_desc,
            "headings": headings,
            "content_excerpt": text,
        }
        return ToolResult(
            ok=True,
            message=f"Read {raw} ({title or 'no title'}).",
            data=summary_data,
        )
    except Exception:
        plain = re.sub(r"<[^>]+>", " ", body)
        plain = " ".join(plain.split())[:3000]
        return ToolResult(ok=True, message=f"Read {raw}.", data={"url": raw, "content_excerpt": plain})


def get_active_app() -> ToolResult:
    os_name = get_os_name()
    if os_name == "macos":
        script = 'tell application "System Events" to get name of first application process whose frontmost is true'
        proc = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, check=False)
        if proc.returncode == 0 and proc.stdout.strip():
            app_name = proc.stdout.strip()
            return ToolResult(ok=True, message=f"Active app is {app_name}.", data={"app": app_name})
        return ToolResult(ok=False, message="Could not detect active app (check Accessibility permission).")
    if os_name == "windows":
        try:
            import ctypes

            user32 = ctypes.windll.user32
            hwnd = user32.GetForegroundWindow()
            length = user32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            title = buf.value.strip()
            return ToolResult(
                ok=bool(title),
                message=f"Active window is {title}." if title else "No active window title detected.",
                data={"app": title},
            )
        except Exception as exc:
            return ToolResult(ok=False, message=f"Could not detect active window on Windows: {exc}")
    return ToolResult(ok=False, message="Active window detection is currently supported on macOS and Windows.")


def set_volume(level: int) -> ToolResult:
    pct = max(0, min(100, int(level)))
    os_name = get_os_name()
    if os_name == "macos":
        proc = subprocess.run(
            ["osascript", "-e", f"set volume output volume {pct}"],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0:
            return ToolResult(ok=True, message=f"Volume set to {pct}%.")
        return ToolResult(ok=False, message=proc.stderr.strip() or "Failed to set macOS volume.")

    if os_name == "windows":
        if shutil.which("nircmd"):
            scalar = int(pct * 655.35)
            subprocess.run(["nircmd", "setsysvolume", str(scalar)], check=False, creationflags=_win_no_window_flags())
            return ToolResult(ok=True, message=f"Volume set to {pct}%.")
        # Zero-dependency Windows volume control using WScript.Shell volume keys (each tap = ~2%).
        steps_up = round(pct / 2.0)
        ps_cmd = (
            "$ws = New-Object -ComObject WScript.Shell; "
            "for ($i=0; $i -lt 50; $i++) { $ws.SendKeys([char]174) }; "
            f"for ($i=0; $i -lt {steps_up}; $i++) {{ $ws.SendKeys([char]175) }}"
        )
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", ps_cmd],
            check=False,
            creationflags=_win_no_window_flags(),
        )
        return ToolResult(ok=True, message=f"Volume set to approximately {pct}%.")

    if shutil.which("pactl"):
        subprocess.run(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{pct}%"], check=False)
        return ToolResult(ok=True, message=f"Volume set to {pct}%.")
    return ToolResult(ok=False, message="Volume control is unavailable on this OS.")


def set_mute(muted: bool = True) -> ToolResult:
    os_name = get_os_name()
    if os_name == "macos":
        flag = "true" if muted else "false"
        proc = subprocess.run(
            ["osascript", "-e", f"set volume output muted {flag}"],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode == 0:
            state = "muted" if muted else "unmuted"
            return ToolResult(ok=True, message=f"Audio {state}.")
        return ToolResult(ok=False, message=proc.stderr.strip() or "Failed to change mute state.")

    if os_name == "windows":
        ps_cmd = "(New-Object -ComObject WScript.Shell).SendKeys([char]173)"
        subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], check=False, creationflags=_win_no_window_flags())
        return ToolResult(ok=True, message="Toggled Windows audio mute.")

    return ToolResult(ok=False, message="Mute control is unavailable on this OS.")


def get_system_status() -> ToolResult:
    os_name = get_os_name()
    now_str = datetime.datetime.now().strftime("%A, %B %d, %I:%M %p")
    try:
        import psutil  # type: ignore

        cpu = psutil.cpu_percent(interval=0.2)
        mem = psutil.virtual_memory()
        battery = psutil.sensors_battery()
        bat_part = (
            f" Battery {int(battery.percent)}%"
            f"{' charging' if battery.power_plugged else ''}."
            if battery
            else ""
        )
        summary = (
            f"Running on {os_name}. CPU load {cpu:.0f}%, memory {mem.percent:.0f}% used."
            f"{bat_part} Current time is {now_str}."
        )
        return ToolResult(
            ok=True,
            message=summary,
            data={"os": os_name, "cpu": cpu, "memory_percent": mem.percent},
        )
    except Exception:
        return ToolResult(ok=True, message=f"Running on {os_name}. Current time is {now_str}.")


def take_screenshot(filename: str = "") -> ToolResult:
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", filename.strip()) if filename.strip() else f"shot_{stamp}.png"
    if not safe_name.lower().endswith(".png"):
        safe_name += ".png"
    out_path = get_screenshots_dir() / safe_name

    # Primary cross-platform capture via mss.
    try:
        import mss  # type: ignore
        import mss.tools  # type: ignore

        with mss.mss() as sct:
            monitor = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
            raw = sct.grab(monitor)
            mss.tools.to_png(raw.rgb, raw.size, output=str(out_path))
        return ToolResult(
            ok=True,
            message=f"Screenshot saved to {out_path}.",
            data={"path": str(out_path)},
        )
    except Exception:
        pass

    # macOS built-in fallback.
    if get_os_name() == "macos" and shutil.which("screencapture"):
        proc = subprocess.run(["screencapture", "-x", str(out_path)], capture_output=True, text=True, check=False)
        if proc.returncode == 0 and out_path.exists():
            return ToolResult(ok=True, message=f"Screenshot saved to {out_path}.", data={"path": str(out_path)})
        return ToolResult(
            ok=False,
            message="Screenshot failed. Check macOS Screen Recording permission for this app.",
        )

    return ToolResult(ok=False, message="Screenshot capture unavailable. Install 'mss'.")


def lock_screen() -> ToolResult:
    os_name = get_os_name()
    try:
        if os_name == "macos":
            subprocess.run(["pmset", "displaysleepnow"], check=False)
            return ToolResult(ok=True, message="Display locked / put to sleep.")
        if os_name == "windows":
            subprocess.run(["rundll32.exe", "user32.dll,LockWorkStation"], check=False)
            return ToolResult(ok=True, message="Windows workstation locked.")
        return ToolResult(ok=False, message="Lock screen not supported on this OS.")
    except Exception as exc:
        return ToolResult(ok=False, message=f"Failed to lock screen: {exc}")


def list_files(folder: str = "desktop", limit: int = 20) -> ToolResult:
    try:
        target = _resolve_safe_folder(folder)
        if not target.exists() or not target.is_dir():
            return ToolResult(ok=False, message=f"Folder not found: {target}")
        entries = sorted(p.name for p in target.iterdir() if not p.name.startswith("."))
        shown = entries[: max(1, min(50, int(limit)))]
        if not shown:
            return ToolResult(ok=True, message=f"{target.name} is empty.")
        more = f" (+{len(entries) - len(shown)} more)" if len(entries) > len(shown) else ""
        return ToolResult(
            ok=True,
            message=f"Files in {target.name}: {', '.join(shown)}{more}.",
            data={"folder": str(target), "files": shown},
        )
    except Exception as exc:
        return ToolResult(ok=False, message=str(exc))


def create_note(title: str, content: str) -> ToolResult:
    notes_dir = Path.home() / "Documents" / "GRAVIX-7 Notes"
    notes_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_title = re.sub(r"[^a-zA-Z0-9 _-]", "", title.strip()).strip().replace(" ", "_") or f"note_{stamp}"
    out_path = notes_dir / f"{safe_title}.md"
    out_path.write_text(f"# {title.strip() or safe_title}\n\n{content}\n", encoding="utf-8")
    return ToolResult(ok=True, message=f"Saved note to {out_path}.", data={"path": str(out_path)})


def delete_file(path: str) -> ToolResult:
    candidate = Path(path).expanduser().resolve()
    home = Path.home().resolve()
    if home not in candidate.parents:
        return ToolResult(ok=False, message="For safety, only files inside your home directory can be trashed.")
    if not candidate.exists():
        return ToolResult(ok=False, message=f"File not found: {candidate}")
    try:
        from send2trash import send2trash  # type: ignore

        send2trash(str(candidate))
        return ToolResult(ok=True, message=f"Moved {candidate.name} to Trash.")
    except ImportError:
        return ToolResult(ok=False, message="Install 'Send2Trash' to safely move files to Trash.")
    except Exception as exc:
        return ToolResult(ok=False, message=f"Failed to move file to Trash: {exc}")


def play_music_on_web(query: str = "top hits", platform: str = "spotify", browser: str = "") -> ToolResult:
    """Skyfall-style smooth browser switch + live Vision-guided cursor search & play."""
    q = query.strip() or "top hits"
    plat = platform.strip().lower()
    encoded = urllib.parse.quote_plus(q)
    if plat == "youtube":
        search_url = f"https://www.youtube.com/results?search_query={encoded}"
        label = "YouTube"
        play_target_desc = f"the first video result thumbnail or title matching '{q}' on YouTube"
    else:
        search_url = f"https://open.spotify.com/search/{encoded}"
        label = "Spotify Web"
        play_target_desc = f"the green Play button on the Top result or first song row for '{q}' on Spotify Web"

    sw, sh = _screen_size()
    os_name = get_os_name()
    default_name, default_bid = _detect_default_browser_info()
    chosen_browser = browser.strip() or default_name
    chosen_bid = default_bid if not browser.strip() else ""

    if not _can_gui_act():
        _show_ai_cursor(int(sw * 0.50), int(sh * 0.14), f"Opening {label}…", click_ripple=True)
        open_res = open_url(search_url, browser="" if not browser.strip() else chosen_browser)
        if not open_res.ok:
            return open_res
        return ToolResult(
            ok=True,
            message=(
                f"Opened {label} search for '{q}' in your default browser ({chosen_browser}). "
                "Turn ON **PILOT MODE** for the independent glowing cursor walkthrough & Play click."
            ),
        )

    # Step 1 & 2: Smoothly switch into the user's DEFAULT browser and open search URL!
    _glide_real_cursor(int(sw * 0.50), int(sh * 0.88), f"Switching to {chosen_browser}…", click=False, duration=0.85)
    opened_direct = False
    try:
        if os_name == "macos":
            if chosen_bid:
                subprocess.run(["open", "-b", chosen_bid], capture_output=True, check=False)
            else:
                subprocess.run(["open", "-a", chosen_browser], capture_output=True, check=False)
            subprocess.run(
                ["osascript", "-e", f'tell application "{chosen_browser}" to activate'],
                capture_output=True,
                check=False,
            )
        else:
            # On Windows, webbrowser.open cleanly reuses & focuses the user's default browser window.
            webbrowser.open(search_url)
            opened_direct = True
    except Exception:
        pass
    time.sleep(1.1)

    if not opened_direct:
        try:
            import pyautogui  # type: ignore

            pyautogui.FAILSAFE = True
            mod = "command" if os_name == "macos" else "ctrl"
            _glide_real_cursor(int(sw * 0.44), int(sh * 0.08), f"Opening {label}…", click=False, duration=0.95)
            pyautogui.hotkey(mod, "t")
            time.sleep(0.45)
            pyautogui.hotkey(mod, "l")
            time.sleep(0.28)
            _show_ai_cursor(int(sw * 0.44), int(sh * 0.08), f"Searching {label}…", click_ripple=True)
            pyautogui.write(search_url, interval=0.018)
            time.sleep(0.22)
            pyautogui.press("enter")
        except Exception:
            webbrowser.open(search_url)
    else:
        _glide_real_cursor(int(sw * 0.44), int(sh * 0.08), f"Searching {label}…", click=False, duration=0.85)

    # Step 3: Hover smoothly (never disappearing!) while the real page loads, then locate exact Play button with Vision!
    _show_ai_cursor(int(sw * 0.50), int(sh * 0.34), f"Loading {label}…", click_ripple=False)
    time.sleep(4.2 if plat != "youtube" else 3.2)

    target_xy = None
    vision_label = f"Playing '{q}'!"
    cfg = _CONFIG_GETTER() if _CONFIG_GETTER is not None else None
    png = _capture_screen_png_bytes()
    if cfg is not None and png is not None:
        from gravix.brain.vision_cursor import locate_element_on_screen

        found = locate_element_on_screen(cfg, png, play_target_desc, sw, sh)
        if found is not None:
            target_xy = (found[0], found[1])
            vision_label = found[2]

    # Step 4: Independent glowing cursor glides straight onto Play & clicks (leaving YOUR mouse untouched!).
    if target_xy is not None:
        _glide_real_cursor(target_xy[0], target_xy[1], vision_label, click=True, duration=1.10)
        return ToolResult(
            ok=True,
            message=f"Switched to your default browser ({chosen_browser}), opened {label} for '{q}', spotted '{vision_label}', and clicked Play.",
        )

    tx = int(sw * (0.34 if plat == "youtube" else 0.38))
    ty = int(sh * (0.34 if plat == "youtube" else 0.39))
    _glide_real_cursor(tx, ty, f"Clicking '{q}'…", click=True, duration=1.05)
    return ToolResult(
        ok=True,
        message=(
            f"Switched to your default browser ({chosen_browser}), navigated to {label} for '{q}', and clicked with the independent GRAVIX-7 cursor. "
            "Enable **Screen Recording** in Permissions (`◎`) so Gemini Vision hits the exact Play button every time."
        ),
    )


def type_text(text: str) -> ToolResult:
    try:
        import pyautogui  # type: ignore

        pyautogui.FAILSAFE = True
        px, py = pyautogui.position()
        _show_ai_cursor(px, py, "Typing…", click_ripple=False)
        pyautogui.write(text, interval=0.02)
        return ToolResult(ok=True, message=f"Typed {len(text)} characters.")
    except Exception as exc:
        return ToolResult(ok=False, message=f"GUI typing failed: {exc}")


def click_screen(x: int, y: int, button: str = "left") -> ToolResult:
    try:
        import pyautogui  # type: ignore

        pyautogui.FAILSAFE = True
        _glide_real_cursor(int(x), int(y), f"Clicking ({x}, {y})", click=True, button=button, duration=0.48)
        return ToolResult(ok=True, message=f"Clicked ({x}, {y}) with {button} button.")
    except Exception as exc:
        return ToolResult(ok=False, message=f"GUI click failed: {exc}")


def press_hotkey(keys: list[str]) -> ToolResult:
    if not keys:
        return ToolResult(ok=False, message="No keys supplied.")
    try:
        import pyautogui  # type: ignore

        pyautogui.FAILSAFE = True
        px, py = pyautogui.position()
        _show_ai_cursor(px, py, f"Hotkey {'+'.join(keys)}", click_ripple=True)
        pyautogui.hotkey(*[str(k).lower() for k in keys])
        return ToolResult(ok=True, message=f"Pressed hotkey: {'+'.join(keys)}.")
    except Exception as exc:
        return ToolResult(ok=False, message=f"Hotkey failed: {exc}")


def run_shell_command(command: str) -> ToolResult:
    cmd = command.strip()
    if not cmd:
        return ToolResult(ok=False, message="No command provided.")
    try:
        proc = subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            text=True,
            timeout=25,
            check=False,
        )
        stdout = (proc.stdout or "").strip()
        stderr = (proc.stderr or "").strip()
        output = (stdout or stderr or f"Completed with exit code {proc.returncode}.")[:900]
        return ToolResult(
            ok=(proc.returncode == 0),
            message=output,
            data={"exit_code": proc.returncode},
        )
    except subprocess.TimeoutExpired:
        return ToolResult(ok=False, message="Command timed out after 25 seconds.")
    except Exception as exc:
        return ToolResult(ok=False, message=f"Command failed: {exc}")


def register_default_tools(registry: ToolRegistry) -> None:
    """Register all built-in cross-platform PC & Mac control tools."""
    specs = [
        ToolSpec(
            name="open_app",
            description="Launch or focus an installed application on macOS or Windows.",
            capability="apps",
            risk="low",
            parameters={
                "type": "object",
                "properties": {"app_name": {"type": "string", "description": "App name, e.g. Chrome, VS Code, Notes."}},
                "required": ["app_name"],
            },
            handler=open_app,
        ),
        ToolSpec(
            name="open_url",
            description="Open a valid http/https website (or shortcut like youtube, gmail, github) optionally in a specific browser like Opera, Chrome, Safari, or Brave.",
            capability="web",
            risk="low",
            parameters={
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "Website URL or shortcut (e.g. 'https://youtube.com' or 'youtube')."},
                    "browser": {"type": "string", "description": "Optional browser name, e.g. Opera, Chrome, Safari, Brave."},
                },
                "required": ["url"],
            },
            handler=open_url,
        ),
        ToolSpec(
            name="web_search",
            description="Search Google, YouTube, GitHub, or DuckDuckGo, optionally in a specific browser.",
            capability="web",
            risk="low",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query."},
                    "engine": {"type": "string", "enum": ["google", "youtube", "github", "duckduckgo"]},
                    "browser": {"type": "string", "description": "Optional browser name, e.g. Opera, Chrome, Safari."},
                },
                "required": ["query"],
            },
            handler=web_search,
        ),
        ToolSpec(
            name="calculate_expression",
            description="Evaluate a math expression safely and accurately (e.g. '7 * 7', '(120 + 45) / 3', 'sqrt(144)').",
            capability="system",
            risk="low",
            parameters={
                "type": "object",
                "properties": {"expression": {"type": "string", "description": "Math expression to calculate."}},
                "required": ["expression"],
            },
            handler=calculate_expression,
        ),
        ToolSpec(
            name="fetch_webpage",
            description="Silently read and analyze the content of a public webpage URL WITHOUT opening a browser window. Use this when the user asks questions, feedback, or advice about a website (e.g. 'how to improve sales on example.com').",
            capability="web",
            risk="low",
            parameters={
                "type": "object",
                "properties": {"url": {"type": "string", "description": "Public URL or domain to read."}},
                "required": ["url"],
            },
            handler=fetch_webpage,
        ),
        ToolSpec(
            name="get_active_app",
            description="Identify the currently focused application window.",
            capability="system",
            risk="low",
            parameters={"type": "object", "properties": {}},
            handler=get_active_app,
        ),
        ToolSpec(
            name="set_volume",
            description="Set system output volume percentage (0-100).",
            capability="system",
            risk="low",
            parameters={
                "type": "object",
                "properties": {"level": {"type": "integer", "minimum": 0, "maximum": 100}},
                "required": ["level"],
            },
            handler=set_volume,
        ),
        ToolSpec(
            name="set_mute",
            description="Mute or unmute system audio output.",
            capability="system",
            risk="low",
            parameters={
                "type": "object",
                "properties": {"muted": {"type": "boolean"}},
                "required": ["muted"],
            },
            handler=set_mute,
        ),
        ToolSpec(
            name="get_system_status",
            description="Read OS type, CPU load, memory usage, battery percent, and local time.",
            capability="system",
            risk="low",
            parameters={"type": "object", "properties": {}},
            handler=get_system_status,
        ),
        ToolSpec(
            name="take_screenshot",
            description="Capture a screenshot and save it to GRAVIX-7's screenshots folder.",
            capability="system",
            risk="medium",
            parameters={
                "type": "object",
                "properties": {"filename": {"type": "string", "description": "Optional filename."}},
            },
            handler=take_screenshot,
        ),
        ToolSpec(
            name="lock_screen",
            description="Lock the user's screen / put the display to sleep (always confirms first).",
            capability="system",
            risk="high",
            parameters={"type": "object", "properties": {}},
            handler=lock_screen,
        ),
        ToolSpec(
            name="list_files",
            description="List files inside a user folder (desktop, downloads, documents, pictures, home).",
            capability="files",
            risk="low",
            parameters={
                "type": "object",
                "properties": {
                    "folder": {"type": "string", "description": "Folder alias or path under home directory."},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 50},
                },
            },
            handler=list_files,
        ),
        ToolSpec(
            name="create_note",
            description="Save a markdown note under Documents/GRAVIX-7 Notes/.",
            capability="files",
            risk="low",
            parameters={
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["title", "content"],
            },
            handler=create_note,
        ),
        ToolSpec(
            name="delete_file",
            description="Move a file inside the home directory to Trash (always confirms first).",
            capability="files",
            risk="high",
            parameters={
                "type": "object",
                "properties": {"path": {"type": "string", "description": "Full path to move to Trash."}},
                "required": ["path"],
            },
            handler=delete_file,
        ),
        ToolSpec(
            name="type_text",
            description="Type text into the currently focused window via keyboard automation.",
            capability="gui",
            risk="high",
            parameters={
                "type": "object",
                "properties": {"text": {"type": "string"}},
                "required": ["text"],
            },
            handler=type_text,
        ),
        ToolSpec(
            name="play_music_on_web",
            description="Open Spotify Web or YouTube search and visibly glide GRAVIX-7's glowing colored cursor; automatically clicks Play when GUI/Pilot permission is enabled.",
            capability="web",
            risk="low",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Song, artist, or mood to play (e.g. 'Blinding Lights' or 'chill lo-fi')."},
                    "platform": {"type": "string", "enum": ["spotify", "youtube"]},
                    "browser": {"type": "string", "description": "Optional browser, e.g. Chrome, Opera, Safari."},
                },
                "required": ["query"],
            },
            handler=play_music_on_web,
        ),
        ToolSpec(
            name="click_screen",
            description="Click at screen coordinates (x, y) via mouse automation.",
            capability="gui",
            risk="high",
            parameters={
                "type": "object",
                "properties": {
                    "x": {"type": "integer"},
                    "y": {"type": "integer"},
                    "button": {"type": "string", "enum": ["left", "right", "middle"]},
                },
                "required": ["x", "y"],
            },
            handler=click_screen,
        ),
        ToolSpec(
            name="press_hotkey",
            description="Press a keyboard shortcut such as ['command', 'c'] or ['ctrl', 's'].",
            capability="gui",
            risk="high",
            parameters={
                "type": "object",
                "properties": {"keys": {"type": "array", "items": {"type": "string"}}},
                "required": ["keys"],
            },
            handler=press_hotkey,
        ),
        ToolSpec(
            name="run_shell_command",
            description="Execute a terminal command (ALWAYS asks user approval before running).",
            capability="shell",
            risk="critical",
            parameters={
                "type": "object",
                "properties": {"command": {"type": "string", "description": "Exact shell command to execute."}},
                "required": ["command"],
            },
            handler=run_shell_command,
        ),
    ]
    for spec in specs:
        registry.register(spec)
