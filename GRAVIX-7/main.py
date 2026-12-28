"""GRAVIX-7 AI Voice Assistant entry point.

Usage:
    python3 main.py              # Launch the glowing PyQt6 desktop HUD
    python3 main.py --cli        # Run in lightweight terminal mode
    python3 main.py --demo-voice # Speak a metallic voice demo
    python3 main.py --check      # Run environment & safety self-check
"""

from __future__ import annotations

import argparse
import sys
import threading

# Ensure Unicode symbols print cleanly in Windows terminals (avoid cp1252 crash).
for _stream in (sys.stdout, sys.stderr):
    if _stream is not None and hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

from gravix import __app_name__, __version__
from gravix.brain.agent import GravixAgent
from gravix.config import AppConfig, get_os_name
from gravix.logger import AuditLogger
from gravix.permissions import get_os_permissions
from gravix.tools.device_tools import register_device_tools
from gravix.tools.registry import ToolRegistry
from gravix.tools.system_tools import register_default_tools
from gravix.voice.tts import GravixVoiceEngine, list_system_voices


def run_self_check() -> int:
    cfg = AppConfig.load()
    audit = AuditLogger()
    reg = ToolRegistry(cfg, audit)
    register_default_tools(reg)
    register_device_tools(reg)

    print(f"{__app_name__} v{__version__} self-check on {get_os_name()}")
    print(f"  Effective AI brain : {cfg.effective_provider()}")
    print(f"  Consent accepted   : {cfg.consent_accepted}")
    print(f"  Registered tools   : {len(reg.list_tools())}")
    voices = list_system_voices()
    print(f"  System EN voices   : {len(voices)} ({', '.join(voices[:4])}{'…' if len(voices) > 4 else ''})")
    print("  OS permissions     :")
    for perm in get_os_permissions():
        state = "GRANTED" if perm.granted is True else ("NEEDS ACCESS" if perm.granted is False else "MANUAL CHECK")
        print(f"    - {perm.title}: {state}")
    return 0


def run_voice_demo() -> int:
    cfg = AppConfig.load()
    engine = GravixVoiceEngine(cfg.voice)
    line = (
        "Greetings. I am GRAVIX-7, your permission-gated desktop assistant. "
        "All authorized systems are online and awaiting your command."
    )
    print(f"Speaking: {line}")
    engine.speak(line)
    return 0


def run_cli() -> int:
    cfg = AppConfig.load()
    if not cfg.consent_accepted:
        print(f"\n=== {__app_name__} First-Run Consent ===")
        print("GRAVIX-7 only controls this computer if you explicitly opt in.")
        ans = input("Enable default safe controls (apps, web, system, files)? [y/N]: ").strip().lower()
        if ans == "y":
            cfg.consent_accepted = True
            cfg.save()
            print("Consent saved. (gui & shell remain OFF by default.)\n")
        else:
            print("Staying in chat-only mode.\n")

    def cli_confirm(name: str, desc: str, args: dict, risk: str) -> bool:
        print(f"\n[APPROVAL REQUIRED | {risk.upper()}] {name}: {desc}")
        print(f"  Args: {args}")
        return input("Allow once? [y/N]: ").strip().lower() == "y"

    audit = AuditLogger()
    abort = threading.Event()
    reg = ToolRegistry(cfg, audit, confirm_callback=cli_confirm, abort_event=abort)
    register_default_tools(reg)
    register_device_tools(reg)
    agent = GravixAgent(cfg, reg, abort_event=abort)
    voice = GravixVoiceEngine(cfg.voice)

    print(f"{__app_name__} CLI ready ({cfg.effective_provider()}). Type 'exit' to quit.\n")
    while True:
        try:
            text = input("You > ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")
            break
        if not text:
            continue
        if text.lower() in {"exit", "quit"}:
            break
        reply = agent.respond(text)
        print(f"GRAVIX-7 > {reply}\n")
        if cfg.voice.enabled:
            voice.speak(reply)
    return 0


def run_gui() -> int:
    try:
        from PyQt6.QtWidgets import QApplication
    except ImportError:
        print("PyQt6 is not installed. Run `pip install -r requirements.txt` or use `python3 main.py --cli`.")
        return 1

    from gravix.ui.main_window import GravixMainWindow

    cfg = AppConfig.load()
    app = QApplication(sys.argv)
    app.setApplicationName(__app_name__)
    win = GravixMainWindow(cfg)
    win.show()
    return app.exec()


def main() -> int:
    parser = argparse.ArgumentParser(description="GRAVIX-7 AI Voice Assistant")
    parser.add_argument("--cli", action="store_true", help="Run in terminal mode")
    parser.add_argument("--check", action="store_true", help="Run environment & permission self-check")
    parser.add_argument("--demo-voice", action="store_true", help="Play metallic voice demo")
    args = parser.parse_args()

    if args.check:
        return run_self_check()
    if args.demo_voice:
        return run_voice_demo()
    if args.cli:
        return run_cli()
    return run_gui()


if __name__ == "__main__":
    raise SystemExit(main())
