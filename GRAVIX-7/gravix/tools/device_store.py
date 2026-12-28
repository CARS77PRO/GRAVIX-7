"""Local registry for named multi-device configurations (iPhone Mirroring, iPhone ntfy, Android ADB)."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import List, Optional

from gravix.config import get_app_data_dir

VALID_DEVICE_TYPES = ("iphone_ntfy", "iphone_mirror", "android_adb")


def get_devices_path() -> Path:
    return get_app_data_dir() / "devices.json"


@dataclass
class SavedDevice:
    name: str
    device_type: str  # 'iphone_ntfy' | 'iphone_mirror' | 'android_adb'
    target: str = ""  # ntfy topic URL/name for iphone_ntfy, ip:port for android_adb, blank for iphone_mirror


class DeviceStore:
    """Thread-safe local JSON store for user-named phones and devices."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or get_devices_path()

    def list_devices(self) -> List[SavedDevice]:
        if not self.path.exists():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        out: List[SavedDevice] = []
        for item in raw if isinstance(raw, list) else []:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name", "")).strip()
            dtype = str(item.get("device_type", "")).strip()
            target = str(item.get("target", "")).strip()
            if name and dtype in VALID_DEVICE_TYPES:
                out.append(SavedDevice(name=name, device_type=dtype, target=target))
        return out

    def _write(self, devices: List[SavedDevice]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps([asdict(d) for d in devices], indent=2), encoding="utf-8")
        if sys.platform != "win32":
            try:
                os.chmod(self.path, 0o600)
            except OSError:
                pass

    def add_device(self, name: str, device_type: str, target: str = "") -> tuple[bool, str]:
        clean_type = device_type.strip().lower()
        if clean_type not in VALID_DEVICE_TYPES:
            return False, f"Invalid device type '{device_type}'. Use one of: {', '.join(VALID_DEVICE_TYPES)}."

        devices = self.list_devices()
        clean_name = name.strip()

        # Require a custom name whenever configuring more than 1 device!
        if len(devices) >= 1 and not clean_name:
            return (
                False,
                "You already have a device saved. Please set a unique name for this new device "
                "(e.g. 'My iPhone', 'Work Android', or 'Tablet').",
            )
        if not clean_name:
            clean_name = {
                "iphone_ntfy": "My iPhone",
                "iphone_mirror": "iPhone Mirror",
                "android_adb": "My Android",
            }[clean_type]

        if any(d.name.lower() == clean_name.lower() for d in devices):
            return False, f"A device named '{clean_name}' already exists. Please choose a different name."

        devices.append(SavedDevice(name=clean_name, device_type=clean_type, target=target.strip()))
        self._write(devices)
        return True, f"Saved device '{clean_name}' ({clean_type})."

    def remove_device(self, name: str) -> bool:
        devices = self.list_devices()
        kept = [d for d in devices if d.name.lower() != name.strip().lower()]
        if len(kept) == len(devices):
            return False
        self._write(kept)
        return True

    def find_by_name(self, query: str) -> Optional[SavedDevice]:
        q = query.strip().lower()
        if not q:
            return None
        devices = self.list_devices()
        for d in devices:
            if d.name.lower() == q:
                return d
        for d in devices:
            if q in d.name.lower() or d.name.lower() in q:
                return d
        return None
