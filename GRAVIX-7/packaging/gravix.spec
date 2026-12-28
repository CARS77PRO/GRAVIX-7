# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for building GRAVIX-7 on macOS (.app) and Windows (.exe)."""

import sys

block_cipher = None

hiddenimports = [
    "pyttsx3.drivers",
    "pyttsx3.drivers.nsss",
    "pyttsx3.drivers.sapi5",
    "pyttsx3.drivers.espeak",
    "sounddevice",
    "speech_recognition",
    "send2trash",
    "mss",
    "cv2",
    "bs4",
    "gravix.vision.hand_tracker",
    "gravix.tools.device_store",
    "gravix.tools.device_tools",
    "gravix.brain.vision_cursor",
    "gravix.ui.ai_cursor",
    "gravix.ui.video_bg",
    "gravix.ui.gravix_widgets",
]

if sys.platform == "win32":
    hiddenimports.extend(["pythoncom", "win32com", "winsound", "winreg", "mediapipe"])
elif sys.platform == "darwin":
    hiddenimports.extend(["Vision", "AVFoundation", "Foundation"])

a = Analysis(
    ["../main.py"],
    pathex=[".."],
    binaries=[],
    datas=[("../assets", "assets")],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "matplotlib", "pandas", "jupyter"],
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="GRAVIX-7",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    target_arch=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    name="GRAVIX-7",
)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="GRAVIX-7.app",
        bundle_identifier="com.gravix7.desktop",
        info_plist={
            "NSMicrophoneUsageDescription": "GRAVIX-7 needs microphone access for push-to-talk voice commands.",
            "NSCameraUsageDescription": "GRAVIX-7 uses your camera for local dual-hand gestures and Pilot air-click.",
            "NSAppleEventsUsageDescription": "GRAVIX-7 uses Automation to adjust volume and launch apps you request.",
            "NSScreenCaptureUsageDescription": "GRAVIX-7 captures screenshots only when you explicitly ask.",
            "CFBundleShortVersionString": "0.7.0",
        },
    )
