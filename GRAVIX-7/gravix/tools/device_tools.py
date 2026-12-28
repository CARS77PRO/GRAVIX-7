"""Opt-in multi-device control: iPhone (Mirroring + 1-tap ntfy) and paired Android (ADB Wi-Fi).

Security design:
- NEVER scans or accesses unauthorized devices on the Wi-Fi network.
- All devices are explicitly configured by the owner inside Settings -> Devices
  (or via paired ADB Wireless Debugging with the phone's 6-digit pairing code).
- Governed by the 'devices' capability toggle (OFF by default) + approval modals.
- NEVER stores or bypasses a phone PIN/passcode/Face ID lock screen.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import urllib.parse
import urllib.request
from typing import Dict, List

from gravix.config import get_os_name
from gravix.tools.device_store import DeviceStore, SavedDevice
from gravix.tools.registry import ToolRegistry, ToolResult, ToolSpec

ANDROID_APP_PACKAGES: Dict[str, str] = {
    "youtube": "com.google.android.youtube",
    "chrome": "com.android.chrome",
    "instagram": "com.instagram.android",
    "whatsapp": "com.whatsapp",
    "spotify": "com.spotify.music",
    "gmail": "com.google.android.gm",
    "maps": "com.google.android.apps.maps",
    "google maps": "com.google.android.apps.maps",
    "settings": "com.android.settings",
    "camera": "com.android.camera",
    "telegram": "org.telegram.messenger",
    "discord": "com.discord",
    "netflix": "com.netflix.mediaclient",
    "play store": "com.android.vending",
}

IPHONE_LINK_SHORTCUTS: Dict[str, str] = {
    "youtube": "https://www.youtube.com",
    "instagram": "https://www.instagram.com",
    "whatsapp": "https://wa.me/",
    "spotify": "https://open.spotify.com",
    "gmail": "https://mail.google.com",
    "maps": "https://maps.apple.com",
    "github": "https://github.com",
    "google": "https://www.google.com",
    "netflix": "https://www.netflix.com",
    "chatgpt": "https://chatgpt.com",
}

HOST_PORT_RE = re.compile(r"^\d{1,3}(?:\.\d{1,3}){3}:\d{2,5}$")


def _adb_bin() -> str | None:
    return shutil.which("adb")


def _adb_missing_result() -> ToolResult:
    return ToolResult(
        ok=False,
        message=(
            "ADB is not installed yet. Install it on macOS with: "
            "`brew install --cask android-platform-tools` (or download Android Platform Tools on Windows), "
            "then enable Wireless Debugging on your Android phone."
        ),
    )


def _run_adb(args: List[str], timeout: int = 12) -> subprocess.CompletedProcess[str]:
    adb = _adb_bin()
    if not adb:
        raise FileNotFoundError("adb not installed")
    return subprocess.run(
        [adb, *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _list_authorized_serials() -> List[str]:
    if not _adb_bin():
        return []
    proc = _run_adb(["devices"], timeout=8)
    serials: List[str] = []
    for line in (proc.stdout or "").splitlines()[1:]:
        parts = line.strip().split()
        if len(parts) >= 2 and parts[1] == "device":
            serials.append(parts[0])
    return serials


def _normalize_ntfy_endpoint(target: str) -> str:
    raw = target.strip()
    if not raw:
        return ""
    if re.match(r"^https?://", raw, flags=re.IGNORECASE):
        return raw
    safe_topic = re.sub(r"[^a-zA-Z0-9_-]", "", raw)
    return f"https://ntfy.sh/{safe_topic}" if safe_topic else ""


def _send_ntfy_push(device: SavedDevice, title: str, message: str, click_url: str = "") -> ToolResult:
    endpoint = _normalize_ntfy_endpoint(device.target)
    if not endpoint:
        return ToolResult(
            ok=False,
            message=f"Device '{device.name}' has no ntfy topic configured. Edit it in Settings → Devices.",
        )
    headers = {
        "Title": title,
        "Tags": "rocket",
    }
    if click_url:
        headers["Click"] = click_url
    try:
        req = urllib.request.Request(
            endpoint,
            data=message.encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            ok = 200 <= resp.status < 300
        if ok:
            return ToolResult(
                ok=True,
                message=f"Sent 1-tap trigger to '{device.name}'! Tap the notification on your iPhone to open it.",
            )
        return ToolResult(ok=False, message=f"ntfy returned HTTP {resp.status}.")
    except Exception as exc:
        return ToolResult(ok=False, message=f"Failed to send notification to '{device.name}': {exc}")


# ------------------------------------------------------------ Public Tools --
def list_paired_devices() -> ToolResult:
    store = DeviceStore()
    saved = store.list_devices()
    parts: List[str] = []
    if saved:
        for d in saved:
            detail = f" ({d.target})" if d.target else ""
            parts.append(f"{d.name} [{d.device_type}]{detail}")
    adb_serials = _list_authorized_serials()
    if adb_serials:
        parts.append(f"Active ADB: {', '.join(adb_serials)}")
    if not parts:
        return ToolResult(
            ok=True,
            message=(
                "No devices configured yet. Open Settings → Devices to add your iPhone "
                "(1-tap ntfy or iPhone Mirroring) or pair an Android phone over Wi-Fi."
            ),
            data={"saved": [], "adb": []},
        )
    return ToolResult(
        ok=True,
        message="Configured devices: " + " | ".join(parts),
        data={"saved": [d.name for d in saved], "adb": adb_serials},
    )


def register_named_device(name: str, device_type: str, target: str = "") -> ToolResult:
    store = DeviceStore()
    ok, msg = store.add_device(name=name, device_type=device_type, target=target)
    return ToolResult(ok=ok, message=msg)


def open_iphone_mirroring() -> ToolResult:
    if get_os_name() != "macos":
        return ToolResult(ok=False, message="Apple iPhone Mirroring is only available on macOS.")
    try:
        proc = subprocess.run(["open", "-a", "iPhone Mirroring"], capture_output=True, text=True, check=False)
        if proc.returncode == 0:
            return ToolResult(
                ok=True,
                message="Opened iPhone Mirroring. Once connected, you can control your iPhone right on your Mac (including with Pilot Mode).",
            )
        return ToolResult(ok=False, message=proc.stderr.strip() or "Could not open iPhone Mirroring.")
    except Exception as exc:
        return ToolResult(ok=False, message=f"Failed to launch iPhone Mirroring: {exc}")


def send_to_iphone(message: str, url: str = "", device_name: str = "") -> ToolResult:
    store = DeviceStore()
    target_dev = store.find_by_name(device_name) if device_name.strip() else None
    if not target_dev:
        iphones = [d for d in store.list_devices() if d.device_type == "iphone_ntfy"]
        if len(iphones) > 1 and not device_name.strip():
            names = ", ".join(d.name for d in iphones)
            return ToolResult(
                ok=False,
                message=f"You have multiple iPhones configured ({names}). Which device name should I send this to?",
            )
        target_dev = iphones[0] if iphones else None
    if not target_dev:
        return ToolResult(
            ok=False,
            message=(
                "No iPhone notification device is set up yet. Open Settings → Devices, "
                "add 'iPhone (ntfy 1-tap)' with your private ntfy topic, and subscribe to that topic in the free ntfy iOS app."
            ),
        )
    click_url = url.strip()
    if click_url and not re.match(r"^https?://", click_url, flags=re.IGNORECASE):
        click_url = IPHONE_LINK_SHORTCUTS.get(click_url.lower(), "https://" + click_url)
    return _send_ntfy_push(target_dev, title="GRAVIX-7", message=message.strip() or "Tap to open", click_url=click_url)


def pair_android_device(ip_port: str, pairing_code: str, device_name: str = "") -> ToolResult:
    if not _adb_bin():
        return _adb_missing_result()
    store = DeviceStore()
    if len(store.list_devices()) >= 1 and not device_name.strip():
        return ToolResult(
            ok=False,
            message="You already have a device saved. Please tell me a name for this new phone before pairing it.",
        )
    target = ip_port.strip()
    code = pairing_code.strip()
    if not HOST_PORT_RE.match(target):
        return ToolResult(ok=False, message="Enter IP:port as e.g. 192.168.1.42:37123.")
    if not re.match(r"^\d{6}$", code):
        return ToolResult(ok=False, message="Pairing code must be the 6-digit code shown on your phone.")
    try:
        proc = _run_adb(["pair", target, code], timeout=15)
        out = ((proc.stdout or "") + " " + (proc.stderr or "")).strip()
        ok = proc.returncode == 0 and "successfully paired" in out.lower()
        if ok:
            store.add_device(device_name or "My Android", "android_adb", target=target)
        return ToolResult(ok=ok, message=out or f"Pairing exited with code {proc.returncode}.")
    except Exception as exc:
        return ToolResult(ok=False, message=f"Pairing failed: {exc}")


def connect_android_device(ip_port: str) -> ToolResult:
    if not _adb_bin():
        return _adb_missing_result()
    target = ip_port.strip()
    if not HOST_PORT_RE.match(target):
        return ToolResult(ok=False, message="Enter IP:port as e.g. 192.168.1.42:5555.")
    try:
        proc = _run_adb(["connect", target], timeout=12)
        out = ((proc.stdout or "") + " " + (proc.stderr or "")).strip()
        ok = proc.returncode == 0 and ("connected to" in out.lower() or "already connected" in out.lower())
        return ToolResult(ok=ok, message=out or f"Connect exited with code {proc.returncode}.")
    except Exception as exc:
        return ToolResult(ok=False, message=f"Connection failed: {exc}")


def _pick_android(device_name: str = "") -> tuple[str | None, ToolResult | None]:
    serials = _list_authorized_serials()
    if not serials:
        return None, ToolResult(
            ok=False,
            message="No authorized Android phone connected. Pair & connect it via ADB Wireless Debugging first.",
        )
    if device_name.strip():
        dev = DeviceStore().find_by_name(device_name)
        if dev and dev.target in serials:
            return dev.target, None
        if device_name.strip() in serials:
            return device_name.strip(), None
    return serials[0], None


def open_app_on_phone(app_name: str, device_name: str = "") -> ToolResult:
    """Smart router: dispatches to named iPhone (ntfy / Mirroring) OR paired Android (ADB)."""
    store = DeviceStore()
    matched = store.find_by_name(device_name) if device_name.strip() else None

    if matched is None and not device_name.strip():
        saved = store.list_devices()
        if len(saved) == 1:
            matched = saved[0]
        elif len(saved) > 1:
            names = ", ".join(d.name for d in saved)
            return ToolResult(
                ok=False,
                message=f"You have multiple devices ({names}). Please specify which device name to use.",
            )

    if matched and matched.device_type == "iphone_mirror":
        return open_iphone_mirroring()

    if matched and matched.device_type == "iphone_ntfy":
        url = IPHONE_LINK_SHORTCUTS.get(app_name.strip().lower(), "")
        if not url and "." in app_name:
            url = app_name.strip()
        msg = f"Tap to open {app_name}" if url else f"Requested app: {app_name}"
        return _send_ntfy_push(matched, title="GRAVIX-7", message=msg, click_url=url)

    # Android ADB path.
    if not _adb_bin():
        return _adb_missing_result()
    serial, err = _pick_android(device_name)
    if err or not serial:
        return err  # type: ignore[return-value]

    key = app_name.strip().lower()
    pkg = ANDROID_APP_PACKAGES.get(key)
    try:
        if key == "youtube":
            proc = _run_adb(["-s", serial, "shell", "am", "start", "-n", "com.google.android.youtube/.HomeActivity"])
            if proc.returncode != 0:
                proc = _run_adb(["-s", serial, "shell", "monkey", "-p", "com.google.android.youtube", "-c", "android.intent.category.LAUNCHER", "1"])
        elif pkg:
            proc = _run_adb(["-s", serial, "shell", "monkey", "-p", pkg, "-c", "android.intent.category.LAUNCHER", "1"])
        else:
            return ToolResult(
                ok=False,
                message=f"Unknown Android app '{app_name}'. Supported: {', '.join(sorted(ANDROID_APP_PACKAGES))}.",
            )
        if proc.returncode == 0:
            return ToolResult(ok=True, message=f"Opened {app_name} on '{matched.name if matched else serial}'.")
        return ToolResult(ok=False, message=(proc.stderr or proc.stdout or "Failed to launch app on phone.").strip())
    except Exception as exc:
        return ToolResult(ok=False, message=f"Phone launch error: {exc}")


def open_url_on_phone(url: str, device_name: str = "") -> ToolResult:
    store = DeviceStore()
    matched = store.find_by_name(device_name) if device_name.strip() else None
    if matched and matched.device_type == "iphone_ntfy":
        return send_to_iphone(f"Tap to open {url}", url=url, device_name=matched.name)

    if not _adb_bin():
        return _adb_missing_result()
    raw = url.strip()
    if not re.match(r"^https?://", raw, flags=re.IGNORECASE):
        raw = "https://" + raw
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return ToolResult(ok=False, message="Only valid http:// or https:// URLs are allowed.")
    serial, err = _pick_android(device_name)
    if err or not serial:
        return err  # type: ignore[return-value]
    try:
        proc = _run_adb(["-s", serial, "shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", raw])
        if proc.returncode == 0:
            return ToolResult(ok=True, message=f"Opened {raw} on '{matched.name if matched else serial}'.")
        return ToolResult(ok=False, message=(proc.stderr or proc.stdout or "Failed to open URL.").strip())
    except Exception as exc:
        return ToolResult(ok=False, message=f"Phone URL error: {exc}")


def wake_or_lock_phone(action: str = "wake", device_name: str = "") -> ToolResult:
    """Wake or lock a paired Android phone. NEVER bypasses PIN/password/biometric locks."""
    store = DeviceStore()
    matched = store.find_by_name(device_name) if device_name.strip() else None
    if matched and matched.device_type in {"iphone_ntfy", "iphone_mirror"}:
        return ToolResult(
            ok=False,
            message=(
                f"'{matched.name}' is an iPhone — Apple blocks remote locking/unlocking over Wi-Fi. "
                "Use iPhone Mirroring on your Mac or unlock directly on the iPhone."
            ),
        )

    if not _adb_bin():
        return _adb_missing_result()
    serial, err = _pick_android(device_name)
    if err or not serial:
        return err  # type: ignore[return-value]
    act = action.strip().lower()
    try:
        if act == "lock":
            proc = _run_adb(["-s", serial, "shell", "input", "keyevent", "223"])
            return ToolResult(ok=(proc.returncode == 0), message=f"Sent sleep/lock to phone ({serial}).")
        proc = _run_adb(["-s", serial, "shell", "input", "keyevent", "224"])
        if proc.returncode != 0:
            return ToolResult(ok=False, message=(proc.stderr or "Failed to wake phone.").strip())
        _run_adb(["-s", serial, "shell", "wm", "dismiss-keyguard"])
        return ToolResult(
            ok=True,
            message=(
                f"Woke phone ({serial}). If a PIN, pattern, or fingerprint lock is enabled, "
                "please unlock it directly on the phone for security."
            ),
        )
    except Exception as exc:
        return ToolResult(ok=False, message=f"Phone screen control error: {exc}")


def phone_media_control(action: str, device_name: str = "") -> ToolResult:
    if not _adb_bin():
        return _adb_missing_result()
    serial, err = _pick_android(device_name)
    if err or not serial:
        return err  # type: ignore[return-value]
    keycodes = {
        "play_pause": "85",
        "pause": "127",
        "play": "126",
        "volume_up": "24",
        "volume_down": "25",
        "mute": "164",
        "home": "3",
        "back": "4",
        "next": "87",
        "prev": "88",
    }
    code = keycodes.get(action.strip().lower())
    if not code:
        return ToolResult(ok=False, message=f"Unsupported action '{action}'. Use: {', '.join(sorted(keycodes))}.")
    try:
        proc = _run_adb(["-s", serial, "shell", "input", "keyevent", code])
        return ToolResult(ok=(proc.returncode == 0), message=f"Sent '{action}' to phone ({serial}).")
    except Exception as exc:
        return ToolResult(ok=False, message=f"Phone control error: {exc}")


def register_device_tools(registry: ToolRegistry) -> None:
    """Register strictly opt-in, explicitly paired iPhone & Android control tools."""
    specs = [
        ToolSpec(
            name="list_paired_devices",
            description="List all named devices configured in Settings -> Devices (iPhone Mirroring, iPhone ntfy, Android ADB) plus active ADB connections.",
            capability="devices",
            risk="low",
            parameters={"type": "object", "properties": {}},
            handler=list_paired_devices,
        ),
        ToolSpec(
            name="register_named_device",
            description="Save a named device (iphone_ntfy, iphone_mirror, or android_adb). Requires a custom name if more than 1 device is saved.",
            capability="devices",
            risk="medium",
            parameters={
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Friendly device name, e.g. 'My iPhone' or 'Work Android'."},
                    "device_type": {"type": "string", "enum": ["iphone_ntfy", "iphone_mirror", "android_adb"]},
                    "target": {"type": "string", "description": "ntfy topic for iphone_ntfy, ip:port for android_adb, blank for iphone_mirror."},
                },
                "required": ["name", "device_type"],
            },
            handler=register_named_device,
        ),
        ToolSpec(
            name="open_iphone_mirroring",
            description="Open Apple's built-in iPhone Mirroring app on macOS to view & control a paired iPhone wirelessly.",
            capability="devices",
            risk="low",
            parameters={"type": "object", "properties": {}},
            handler=open_iphone_mirroring,
        ),
        ToolSpec(
            name="send_to_iphone",
            description="Send a 1-tap push notification (with optional app/URL Click action) to a configured iPhone via its private ntfy topic.",
            capability="devices",
            risk="medium",
            parameters={
                "type": "object",
                "properties": {
                    "message": {"type": "string", "description": "Notification message text."},
                    "url": {"type": "string", "description": "Optional URL or shortcut (youtube, instagram, spotify, etc.)."},
                    "device_name": {"type": "string", "description": "Saved device name if multiple iPhones exist."},
                },
                "required": ["message"],
            },
            handler=send_to_iphone,
        ),
        ToolSpec(
            name="pair_android_device",
            description="Pair the user's own Android phone over Wi-Fi using Wireless Debugging IP:port and 6-digit pairing code.",
            capability="devices",
            risk="high",
            parameters={
                "type": "object",
                "properties": {
                    "ip_port": {"type": "string", "description": "e.g. 192.168.1.42:37123"},
                    "pairing_code": {"type": "string", "description": "6-digit pairing code shown on the phone."},
                    "device_name": {"type": "string", "description": "Friendly name (required when adding a 2nd+ device)."},
                },
                "required": ["ip_port", "pairing_code"],
            },
            handler=pair_android_device,
        ),
        ToolSpec(
            name="connect_android_device",
            description="Connect to a previously paired Android phone over Wi-Fi via ADB.",
            capability="devices",
            risk="high",
            parameters={
                "type": "object",
                "properties": {"ip_port": {"type": "string", "description": "e.g. 192.168.1.42:5555"}},
                "required": ["ip_port"],
            },
            handler=connect_android_device,
        ),
        ToolSpec(
            name="open_app_on_phone",
            description="Open an app (e.g. YouTube, Chrome, Instagram, WhatsApp, Spotify, Gmail) on a named iPhone (ntfy/Mirroring) or paired Android phone (ADB).",
            capability="devices",
            risk="medium",
            parameters={
                "type": "object",
                "properties": {
                    "app_name": {"type": "string", "description": "App name, e.g. YouTube."},
                    "device_name": {"type": "string", "description": "Optional friendly device name if multiple devices exist."},
                },
                "required": ["app_name"],
            },
            handler=open_app_on_phone,
        ),
        ToolSpec(
            name="open_url_on_phone",
            description="Open a valid http/https website on a named iPhone (1-tap ntfy) or paired Android phone (ADB).",
            capability="devices",
            risk="medium",
            parameters={
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "device_name": {"type": "string"},
                },
                "required": ["url"],
            },
            handler=open_url_on_phone,
        ),
        ToolSpec(
            name="wake_or_lock_phone",
            description="Wake or lock a paired Android phone screen. Does NOT bypass PIN/pattern/biometric lock screens; iOS blocks remote lock/unlock.",
            capability="devices",
            risk="high",
            parameters={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["wake", "lock"]},
                    "device_name": {"type": "string"},
                },
                "required": ["action"],
            },
            handler=wake_or_lock_phone,
        ),
        ToolSpec(
            name="phone_media_control",
            description="Send media/navigation controls (play_pause, volume_up, volume_down, mute, home, back, next, prev) to a paired Android phone.",
            capability="devices",
            risk="medium",
            parameters={
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["play_pause", "pause", "play", "volume_up", "volume_down", "mute", "home", "back", "next", "prev"]},
                    "device_name": {"type": "string"},
                },
                "required": ["action"],
            },
            handler=phone_media_control,
        ),
    ]
    for spec in specs:
        registry.register(spec)
