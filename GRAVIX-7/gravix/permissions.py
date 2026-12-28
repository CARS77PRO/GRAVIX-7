"""OS permission checks, settings shortcuts, and capability descriptions."""

from __future__ import annotations

import ctypes
import ctypes.util
import subprocess
import webbrowser
from dataclasses import dataclass
from typing import Dict, List

from gravix.config import get_os_name

CAPABILITY_METADATA: Dict[str, Dict[str, str]] = {
    "apps": {
        "label": "Launch & Focus Apps",
        "description": "Open installed apps like VS Code, Chrome, Finder/Explorer, or Notes.",
        "risk": "low",
    },
    "web": {
        "label": "Websites & Search",
        "description": "Open URLs and launch searches in your default browser.",
        "risk": "low",
    },
    "system": {
        "label": "System Controls",
        "description": "Adjust volume, read battery/CPU stats, capture screenshots, or lock screen.",
        "risk": "medium",
    },
    "files": {
        "label": "File Management",
        "description": "List, open, create notes, or send files to Trash inside your user folders.",
        "risk": "medium",
    },
    "gui": {
        "label": "Mouse & Keyboard Control",
        "description": "Move mouse, click, type text, and press hotkeys on your desktop (opt-in).",
        "risk": "high",
    },
    "shell": {
        "label": "Terminal Commands",
        "description": "Execute shell commands — ALWAYS asks for your approval first (opt-in).",
        "risk": "critical",
    },
    "devices": {
        "label": "Paired Phone & Devices",
        "description": "Control YOUR explicitly paired Android phone over Wi-Fi via ADB (opt-in; never bypasses PIN locks or scans random devices).",
        "risk": "high",
    },
}


@dataclass
class OSPermissionStatus:
    key: str
    title: str
    granted: bool | None  # True=granted, False=denied, None=manual check
    hint: str
    settings_uri: str


def _check_macos_accessibility() -> bool | None:
    """Use ApplicationServices AXIsProcessTrusted() without extra dependencies."""
    try:
        lib_path = "/System/Library/Frameworks/ApplicationServices.framework/ApplicationServices"
        app_services = ctypes.cdll.LoadLibrary(lib_path)
        app_services.AXIsProcessTrusted.restype = ctypes.c_bool
        return bool(app_services.AXIsProcessTrusted())
    except Exception:
        return None


def _check_macos_screen_recording() -> bool | None:
    """Use CoreGraphics CGPreflightScreenCaptureAccess() if available."""
    try:
        lib_path = "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics"
        cg = ctypes.cdll.LoadLibrary(lib_path)
        cg.CGPreflightScreenCaptureAccess.restype = ctypes.c_bool
        return bool(cg.CGPreflightScreenCaptureAccess())
    except Exception:
        return None


def get_os_permissions() -> List[OSPermissionStatus]:
    """Inspect OS-level privacy permissions relevant to GRAVIX-7."""
    os_name = get_os_name()
    if os_name == "macos":
        ax = _check_macos_accessibility()
        sr = _check_macos_screen_recording()
        return [
            OSPermissionStatus(
                key="accessibility",
                title="Accessibility",
                granted=ax,
                hint="Required for mouse, keyboard, and window automation.",
                settings_uri="x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility",
            ),
            OSPermissionStatus(
                key="microphone",
                title="Microphone",
                granted=None,
                hint="Required for push-to-talk voice commands.",
                settings_uri="x-apple.systempreferences:com.apple.preference.security?Privacy_Microphone",
            ),
            OSPermissionStatus(
                key="camera",
                title="Camera",
                granted=None,
                hint="Required for GRAVIX-7 right-hand tracking & air-click Pilot Mode.",
                settings_uri="x-apple.systempreferences:com.apple.preference.security?Privacy_Camera",
            ),
            OSPermissionStatus(
                key="screen_recording",
                title="Screen Recording",
                granted=sr,
                hint="Required for screenshots and visual context.",
                settings_uri="x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture",
            ),
        ]

    if os_name == "windows":
        return [
            OSPermissionStatus(
                key="microphone",
                title="Microphone",
                granted=None,
                hint="Enable desktop app access under Settings → Privacy → Microphone.",
                settings_uri="ms-settings:privacy-microphone",
            ),
            OSPermissionStatus(
                key="camera",
                title="Camera",
                granted=None,
                hint="Enable desktop app access under Settings → Privacy → Camera (for dual-hand gestures).",
                settings_uri="ms-settings:privacy-webcam",
            ),
            OSPermissionStatus(
                key="standard_user",
                title="Standard User Mode",
                granted=True,
                hint="Runs without silent Admin elevation. High-risk actions ask first.",
                settings_uri="",
            ),
        ]

    return [
        OSPermissionStatus(
            key="microphone",
            title="Audio Input",
            granted=None,
            hint="Ensure PulseAudio / PipeWire microphone input is enabled.",
            settings_uri="",
        )
    ]


def open_os_permission_settings(settings_uri: str) -> bool:
    """Open the OS privacy pane for the user to grant permission manually."""
    if not settings_uri:
        return False
    os_name = get_os_name()
    try:
        if os_name == "macos":
            subprocess.Popen(["open", settings_uri])
            return True
        if os_name == "windows":
            webbrowser.open(settings_uri)
            return True
        return webbrowser.open(settings_uri)
    except Exception:
        return False
