"""Cross-platform configuration and permission persistence."""

from __future__ import annotations

import json
import os
import platform
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Dict

APP_DIR_NAME = "GRAVIX-7"

DEFAULT_CAPABILITIES: Dict[str, bool] = {
    "apps": True,     # Launch & focus installed applications
    "web": True,      # Open websites and run web searches
    "system": True,   # Volume, battery/system status, screenshots (lock asks first)
    "files": True,    # List/open/create files inside safe user directories
    "gui": False,     # Mouse & keyboard automation (opt-in)
    "shell": False,   # Run terminal commands (opt-in + always asks confirmation)
    "devices": False, # Explicitly paired local Wi-Fi Android devices via ADB (opt-in)
}

ALWAYS_CONFIRM_TOOLS = frozenset({
    "run_shell_command",
    "lock_screen",
    "delete_file",
    "type_text",
    "click_screen",
    "press_hotkey",
    "pair_android_device",
    "connect_android_device",
    "wake_or_lock_phone",
})


def get_os_name() -> str:
    """Return normalized OS identifier: 'macos', 'windows', or 'linux'."""
    sys_name = platform.system().lower()
    if sys_name == "darwin":
        return "macos"
    if sys_name == "windows":
        return "windows"
    return "linux"


def get_app_data_dir() -> Path:
    """Return the OS-standard per-user data directory for GRAVIX-7.

    Respects GRAVIX_DATA_DIR if set, and falls back to a local folder if the
    OS app-support directory is not writable (e.g. restricted/sandboxed envs).
    """
    override = os.environ.get("GRAVIX_DATA_DIR", "").strip()
    if override:
        app_dir = Path(override).expanduser()
        app_dir.mkdir(parents=True, exist_ok=True)
        return app_dir

    os_name = get_os_name()
    if os_name == "macos":
        base = Path.home() / "Library" / "Application Support"
    elif os_name == "windows":
        base = Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming")))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config")))
    app_dir = base / APP_DIR_NAME
    try:
        app_dir.mkdir(parents=True, exist_ok=True)
        return app_dir
    except OSError:
        fallback = Path.cwd() / ".gravix_data"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


def get_config_path() -> Path:
    return get_app_data_dir() / "config.json"


def get_audit_log_path() -> Path:
    return get_app_data_dir() / "audit.jsonl"


def get_screenshots_dir() -> Path:
    out = get_app_data_dir() / "screenshots"
    out.mkdir(parents=True, exist_ok=True)
    return out


def get_handprint_path() -> Path:
    return get_app_data_dir() / "handprint.json"


@dataclass
class VoiceConfig:
    enabled: bool = True
    effect_intensity: float = 0.65  # 0.0 (clean) .. 1.0 (heavy metallic cybernetic)
    pitch_semitones: float = -2.8   # Deeper authoritative tone
    rate_wpm: int = 165             # Slightly calm, deliberate cadence
    preferred_voice: str = ""       # Empty = auto-pick best installed system voice
    use_wake_phrase: bool = False
    wake_phrase: str = "gravix"


DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"

DEPRECATED_GEMINI_MODELS = frozenset({
    "gemini-2.5-flash",
    "gemini-2.0-flash",
    "gemini-1.5-flash",
    "gemini-1.5-pro",
})


@dataclass
class BrainConfig:
    provider: str = "offline"       # 'offline' | 'gemini' | 'openai_compatible'
    gemini_api_key: str = ""
    gemini_model: str = DEFAULT_GEMINI_MODEL
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"


@dataclass
class AppConfig:
    consent_accepted: bool = False
    capabilities: Dict[str, bool] = field(default_factory=lambda: dict(DEFAULT_CAPABILITIES))
    confirm_sensitive_actions: bool = True
    orb_style: str = "singularity"      # 'eclipse' (GRAVIX-7 dot-matrix) | 'singularity' (video) | 'solar' (plasma)
    voice: VoiceConfig = field(default_factory=VoiceConfig)
    brain: BrainConfig = field(default_factory=BrainConfig)

    @classmethod
    def load(cls, path: Path | None = None) -> "AppConfig":
        cfg_path = path or get_config_path()
        if not cfg_path.exists():
            return cls()
        try:
            raw = json.loads(cfg_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return cls()

        caps = dict(DEFAULT_CAPABILITIES)
        if isinstance(raw.get("capabilities"), dict):
            for key, value in raw["capabilities"].items():
                if key in caps:
                    caps[key] = bool(value)

        voice_raw = raw.get("voice") if isinstance(raw.get("voice"), dict) else {}
        voice = VoiceConfig(
            enabled=bool(voice_raw.get("enabled", True)),
            effect_intensity=float(min(1.0, max(0.0, voice_raw.get("effect_intensity", 0.65)))),
            pitch_semitones=float(min(4.0, max(-8.0, voice_raw.get("pitch_semitones", -2.8)))),
            rate_wpm=int(min(260, max(110, voice_raw.get("rate_wpm", 165)))),
            preferred_voice=str(voice_raw.get("preferred_voice", "")),
            use_wake_phrase=bool(voice_raw.get("use_wake_phrase", False)),
            wake_phrase=str(voice_raw.get("wake_phrase", "gravix")).strip().lower() or "gravix",
        )

        brain_raw = raw.get("brain") if isinstance(raw.get("brain"), dict) else {}
        provider = str(brain_raw.get("provider", "offline"))
        if provider not in {"offline", "gemini", "openai_compatible"}:
            provider = "offline"
        gemini_model = str(brain_raw.get("gemini_model", DEFAULT_GEMINI_MODEL)).strip() or DEFAULT_GEMINI_MODEL
        # Auto-upgrade deprecated model names so existing configs start working immediately.
        if gemini_model in DEPRECATED_GEMINI_MODELS:
            gemini_model = DEFAULT_GEMINI_MODEL
        brain = BrainConfig(
            provider=provider,
            gemini_api_key=str(brain_raw.get("gemini_api_key", "")),
            gemini_model=gemini_model,
            openai_api_key=str(brain_raw.get("openai_api_key", "")),
            openai_base_url=str(brain_raw.get("openai_base_url", "https://api.openai.com/v1")),
            openai_model=str(brain_raw.get("openai_model", "gpt-4o-mini")),
        )

        orb_style = str(raw.get("orb_style", "singularity")).strip().lower()
        if orb_style not in {"eclipse", "singularity", "solar"}:
            orb_style = "singularity"

        return cls(
            consent_accepted=bool(raw.get("consent_accepted", False)),
            capabilities=caps,
            confirm_sensitive_actions=bool(raw.get("confirm_sensitive_actions", True)),
            orb_style=orb_style,
            voice=voice,
            brain=brain,
        )

    def save(self, path: Path | None = None) -> Path:
        cfg_path = path or get_config_path()
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        payload = asdict(self)
        cfg_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        # Protect stored API keys from other local users on POSIX systems.
        if sys.platform != "win32":
            try:
                os.chmod(cfg_path, 0o600)
            except OSError:
                pass
        return cfg_path

    def effective_provider(self) -> str:
        """Return the active provider, falling back to 'offline' if keys are missing."""
        if self.brain.provider == "gemini" and self.brain.gemini_api_key.strip():
            return "gemini"
        if self.brain.provider == "openai_compatible":
            # Allow local Ollama / LM Studio endpoints without an API key.
            url = self.brain.openai_base_url.lower()
            is_local = "localhost" in url or "127.0.0.1" in url
            if self.brain.openai_api_key.strip() or is_local:
                return "openai_compatible"
        return "offline"
