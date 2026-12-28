"""Consent, human-in-the-loop approval, and settings dialogs (molten obsidian theme)."""

from __future__ import annotations

import json
import threading
from typing import Any, Dict

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from gravix.brain.agent import test_gemini_connection
from gravix.config import DEFAULT_GEMINI_MODEL, AppConfig
from gravix.permissions import CAPABILITY_METADATA
from gravix.tools.device_store import DeviceStore
from gravix.voice.tts import GravixVoiceEngine, list_system_voices

DARK_DIALOG_STYLE = """
QDialog {
    background-color: #080404;
    color: #F4EAE4;
    font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "Segoe UI", Roboto, sans-serif;
}
QLabel { color: #EFE3DC; }
QCheckBox { color: #EFE3DC; spacing: 8px; }
QCheckBox::indicator { width: 16px; height: 16px; border: 1px solid #5E2B1E; border-radius: 3px; background: #120907; }
QCheckBox::indicator:checked { background: #E84418; border-color: #FF8A4C; }
QLineEdit, QComboBox, QTextEdit {
    background-color: #120908;
    color: #F7ECE6;
    border: 1px solid #4A2218;
    border-radius: 6px;
    padding: 6px 8px;
}
QLineEdit:focus, QComboBox:focus { border-color: #FF6A28; }
QPushButton {
    background-color: #180C0A;
    color: #F4EAE4;
    border: 1px solid #4D2419;
    border-radius: 7px;
    padding: 8px 14px;
    font-weight: 600;
}
QPushButton:hover { border-color: #FF6A28; background-color: #26120D; }
QPushButton#primaryBtn {
    background-color: #C83612;
    border-color: #FF7838;
    color: #FFFFFF;
}
QPushButton#primaryBtn:hover { background-color: #E5451A; }
QPushButton#dangerBtn {
    background-color: #36110C;
    border-color: #FF4A28;
    color: #FFDCD4;
}
QTabWidget::pane { border: 1px solid #3D1C14; border-radius: 8px; background: #0C0606; }
QTabBar::tab {
    background: #120808; color: #A68D84; padding: 8px 14px; border: 1px solid #361811;
    border-top-left-radius: 6px; border-top-right-radius: 6px; margin-right: 4px;
}
QTabBar::tab:selected { background: #210F0B; color: #FFF2EA; border-color: #FF6A28; }
"""


class ConsentDialog(QDialog):
    """First-run explicit opt-in permission screen."""

    def __init__(self, config: AppConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.config = config
        self.setWindowTitle("GRAVIX-7 — Authorization & Consent")
        self.setMinimumWidth(520)
        self.setStyleSheet(DARK_DIALOG_STYLE)
        self._checks: Dict[str, QCheckBox] = {}

        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(22, 20, 22, 20)

        title = QLabel("AUTHORIZATION REQUIRED")
        title.setStyleSheet("font-size: 15px; font-weight: 800; color: #FF7034; letter-spacing: 3px;")
        layout.addWidget(title)

        intro = QLabel(
            "GRAVIX-7 only controls this computer after you explicitly grant permission. "
            "Select which capabilities to allow below. Sensitive actions (terminal commands, "
            "locking screen, trashing files, Pilot mouse/keyboard control) ALWAYS ask first."
        )
        intro.setWordWrap(True)
        intro.setStyleSheet("color: #CBB7AE; font-size: 13px;")
        layout.addWidget(intro)

        for key, meta in CAPABILITY_METADATA.items():
            safe_label = meta["label"].replace("&", "&&")
            cb = QCheckBox(f"{safe_label}  [{meta['risk'].upper()}]")
            cb.setChecked(self.config.capabilities.get(key, False))
            cb.setToolTip(meta["description"])
            self._checks[key] = cb
            layout.addWidget(cb)

            desc = QLabel(meta["description"])
            desc.setWordWrap(True)
            desc.setStyleSheet("color: #937C72; font-size: 11px; margin-left: 24px; margin-bottom: 4px;")
            layout.addWidget(desc)

        note = QLabel("Tip: Press Esc anytime to trigger the Emergency Stop.")
        note.setWordWrap(True)
        note.setStyleSheet("color: #AD958B; font-size: 11px; padding-top: 4px;")
        layout.addWidget(note)

        btns = QHBoxLayout()
        skip_btn = QPushButton("Chat Only (No Control)")
        skip_btn.clicked.connect(self._stay_chat_only)
        accept_btn = QPushButton("Accept && Enable Selected")
        accept_btn.setObjectName("primaryBtn")
        accept_btn.clicked.connect(self._accept_selected)
        btns.addWidget(skip_btn)
        btns.addStretch()
        btns.addWidget(accept_btn)
        layout.addLayout(btns)

    def _stay_chat_only(self) -> None:
        self.config.consent_accepted = False
        for key in self.config.capabilities:
            self.config.capabilities[key] = False
        self.config.save()
        self.reject()

    def _accept_selected(self) -> None:
        self.config.consent_accepted = True
        for key, cb in self._checks.items():
            self.config.capabilities[key] = cb.isChecked()
        self.config.save()
        self.accept()


class ApprovalDialog(QDialog):
    """Human-in-the-loop modal for sensitive or critical tool requests."""

    def __init__(
        self,
        tool_name: str,
        description: str,
        arguments: Dict[str, Any],
        risk: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("GRAVIX-7 — Action Approval")
        self.setMinimumWidth(460)
        self.setStyleSheet(DARK_DIALOG_STYLE)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        layout.setContentsMargins(20, 18, 20, 18)

        badge_color = "#FF4D28" if risk == "critical" else "#FFB238"
        header = QLabel(f"APPROVAL REQUEST  •  {risk.upper()} RISK")
        header.setStyleSheet(f"font-size: 13px; font-weight: 800; color: {badge_color}; letter-spacing: 2px;")
        layout.addWidget(header)

        tool_lbl = QLabel(f"Action: <b>{tool_name}</b><br>{description}")
        tool_lbl.setWordWrap(True)
        layout.addWidget(tool_lbl)

        payload = QTextEdit()
        payload.setReadOnly(True)
        payload.setMaximumHeight(130)
        payload.setPlainText(json.dumps(arguments, indent=2, ensure_ascii=False))
        payload.setStyleSheet("font-family: ui-monospace, Menlo, Consolas, monospace; font-size: 12px;")
        layout.addWidget(payload)

        btns = QHBoxLayout()
        deny_btn = QPushButton("Deny")
        deny_btn.setObjectName("dangerBtn")
        deny_btn.clicked.connect(self.reject)
        allow_btn = QPushButton("Allow Once")
        allow_btn.setObjectName("primaryBtn")
        allow_btn.clicked.connect(self.accept)
        btns.addWidget(deny_btn)
        btns.addStretch()
        btns.addWidget(allow_btn)
        layout.addLayout(btns)


class SettingsDialog(QDialog):
    """Configure AI provider (Gemini/OpenAI/Ollama/Offline), metallic voice DSP, and safety."""

    def __init__(self, config: AppConfig, voice_engine: GravixVoiceEngine, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.config = config
        self.voice_engine = voice_engine
        self.setWindowTitle("GRAVIX-7 — Settings")
        self.setMinimumWidth(520)
        self.setStyleSheet(DARK_DIALOG_STYLE)

        root = QVBoxLayout(self)
        tabs = QTabWidget()
        root.addWidget(tabs)

        # --- Voice Tab ---
        voice_tab = QWidget()
        vform = QFormLayout(voice_tab)
        vform.setSpacing(10)
        vform.setContentsMargins(16, 16, 16, 16)

        self.voice_enabled = QCheckBox("Enable spoken metallic voice output")
        self.voice_enabled.setChecked(config.voice.enabled)
        vform.addRow(self.voice_enabled)

        self.voice_combo = QComboBox()
        self.voice_combo.addItem("Auto (recommended deep voice)", "")
        for v in list_system_voices():
            self.voice_combo.addItem(v, v)
        idx = self.voice_combo.findData(config.voice.preferred_voice)
        if idx >= 0:
            self.voice_combo.setCurrentIndex(idx)
        vform.addRow("Base System Voice:", self.voice_combo)

        self.intensity_slider = QSlider(Qt.Orientation.Horizontal)
        self.intensity_slider.setRange(0, 100)
        self.intensity_slider.setValue(int(config.voice.effect_intensity * 100))
        self.intensity_lbl = QLabel(f"{self.intensity_slider.value()}%")
        self.intensity_slider.valueChanged.connect(lambda val: self.intensity_lbl.setText(f"{val}%"))
        i_row = QHBoxLayout()
        i_row.addWidget(self.intensity_slider)
        i_row.addWidget(self.intensity_lbl)
        vform.addRow("Metallic Effect:", i_row)

        self.pitch_slider = QSlider(Qt.Orientation.Horizontal)
        self.pitch_slider.setRange(-70, 20)
        self.pitch_slider.setValue(int(config.voice.pitch_semitones * 10))
        self.pitch_lbl = QLabel(f"{config.voice.pitch_semitones:+.1f} st")
        self.pitch_slider.valueChanged.connect(lambda val: self.pitch_lbl.setText(f"{val/10.0:+.1f} st"))
        p_row = QHBoxLayout()
        p_row.addWidget(self.pitch_slider)
        p_row.addWidget(self.pitch_lbl)
        vform.addRow("Voice Depth (Pitch):", p_row)

        self.rate_slider = QSlider(Qt.Orientation.Horizontal)
        self.rate_slider.setRange(120, 230)
        self.rate_slider.setValue(int(config.voice.rate_wpm))
        self.rate_lbl = QLabel(f"{config.voice.rate_wpm} wpm")
        self.rate_slider.valueChanged.connect(lambda val: self.rate_lbl.setText(f"{val} wpm"))
        r_row = QHBoxLayout()
        r_row.addWidget(self.rate_slider)
        r_row.addWidget(self.rate_lbl)
        vform.addRow("Speech Speed:", r_row)

        test_btn = QPushButton("Test Metallic Voice")
        test_btn.clicked.connect(self._test_voice)
        vform.addRow("", test_btn)
        tabs.addTab(voice_tab, "Voice")

        # --- AI Brain Tab ---
        brain_tab = QWidget()
        bform = QFormLayout(brain_tab)
        bform.setSpacing(10)
        bform.setContentsMargins(16, 16, 16, 16)

        self.provider_combo = QComboBox()
        self.provider_combo.addItem("Offline Built-in Commands (No Key Needed)", "offline")
        self.provider_combo.addItem("Google Gemini (Bring Your Own Key)", "gemini")
        self.provider_combo.addItem("OpenAI-Compatible / Groq / Local Ollama", "openai_compatible")
        p_idx = self.provider_combo.findData(config.brain.provider)
        if p_idx >= 0:
            self.provider_combo.setCurrentIndex(p_idx)
        bform.addRow("AI Provider:", self.provider_combo)

        self.gemini_key = QLineEdit(config.brain.gemini_api_key)
        self.gemini_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.gemini_key.setPlaceholderText("AIza...")
        bform.addRow("Gemini API Key:", self.gemini_key)

        self.gemini_model = QComboBox()
        self.gemini_model.setEditable(True)
        for m in (
            "gemini-3.5-flash-lite",
            "gemini-3.1-flash-lite",
            "gemini-3.5-flash",
            "gemini-flash-latest",
            "gemini-pro-latest",
        ):
            self.gemini_model.addItem(m)
        self.gemini_model.setCurrentText(config.brain.gemini_model or DEFAULT_GEMINI_MODEL)
        bform.addRow("Gemini Model:", self.gemini_model)

        self.test_ai_btn = QPushButton("Test AI Brain Connection")
        self.test_ai_lbl = QLabel("")
        self.test_ai_lbl.setWordWrap(True)
        self.test_ai_lbl.setStyleSheet("color: #B49688; font-size: 11px;")
        self.test_ai_btn.clicked.connect(self._test_ai)
        bform.addRow(self.test_ai_btn, self.test_ai_lbl)

        self.orb_style_combo = QComboBox()
        self.orb_style_combo.addItem("Eclipse (GRAVIX-7 Dot-Matrix)", "eclipse")
        self.orb_style_combo.addItem("Singularity (Live Video Black Hole)", "singularity")
        self.orb_style_combo.addItem("Solar Core (Plasma Sphere)", "solar")
        s_idx = self.orb_style_combo.findData(config.orb_style)
        if s_idx >= 0:
            self.orb_style_combo.setCurrentIndex(s_idx)
        bform.addRow("Core Visual:", self.orb_style_combo)

        self.openai_url = QLineEdit(config.brain.openai_base_url)
        self.openai_url.setPlaceholderText("http://localhost:11434/v1 for Ollama")
        bform.addRow("OpenAI Base URL:", self.openai_url)

        self.openai_key = QLineEdit(config.brain.openai_api_key)
        self.openai_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.openai_key.setPlaceholderText("sk-... (blank allowed for local Ollama)")
        bform.addRow("OpenAI API Key:", self.openai_key)

        self.openai_model = QLineEdit(config.brain.openai_model)
        bform.addRow("OpenAI Model:", self.openai_model)

        key_note = QLabel("Keys are saved locally inside your OS app data folder with restricted permissions.")
        key_note.setWordWrap(True)
        key_note.setStyleSheet("color: #937C72; font-size: 11px;")
        bform.addRow(key_note)
        tabs.addTab(brain_tab, "AI Brain")

        # --- Safety Tab ---
        safety_tab = QWidget()
        sform = QVBoxLayout(safety_tab)
        sform.setContentsMargins(16, 16, 16, 16)
        self.confirm_cb = QCheckBox("Always ask approval before high-risk actions")
        self.confirm_cb.setChecked(config.confirm_sensitive_actions)
        sform.addWidget(self.confirm_cb)
        s_note = QLabel(
            "Terminal commands, screen locking, file trashing, and mouse/keyboard Pilot control "
            "always trigger a confirmation prompt while this safety lock is enabled."
        )
        s_note.setWordWrap(True)
        s_note.setStyleSheet("color: #A68E84; font-size: 12px;")
        sform.addWidget(s_note)
        sform.addStretch()
        tabs.addTab(safety_tab, "Safety")

        # --- Devices Tab (iPhone Mirroring, iPhone ntfy, Android ADB) ---
        devices_tab = QWidget()
        dlayout = QVBoxLayout(devices_tab)
        dlayout.setContentsMargins(16, 14, 16, 14)
        dlayout.setSpacing(8)
        self._device_store = DeviceStore()

        d_info = QLabel(
            "Add your own iPhone or Android devices below. When adding more than 1 device, "
            "you must give each device a unique name (e.g. 'My iPhone', 'Work Android')."
        )
        d_info.setWordWrap(True)
        d_info.setStyleSheet("color: #A68E84; font-size: 11px;")
        dlayout.addWidget(d_info)

        self.device_list_box = QVBoxLayout()
        self.device_list_box.setSpacing(5)
        dlayout.addLayout(self.device_list_box)

        add_form = QFormLayout()
        add_form.setSpacing(6)
        self.dev_type_combo = QComboBox()
        self.dev_type_combo.addItem("iPhone (1-tap ntfy notification)", "iphone_ntfy")
        self.dev_type_combo.addItem("iPhone Mirroring (built-in macOS)", "iphone_mirror")
        self.dev_type_combo.addItem("Android (paired ADB over Wi-Fi)", "android_adb")
        add_form.addRow("Device Type:", self.dev_type_combo)

        self.dev_name_input = QLineEdit()
        self.dev_name_input.setPlaceholderText("e.g. My iPhone (required for 2nd+ device)")
        add_form.addRow("Device Name:", self.dev_name_input)

        self.dev_target_input = QLineEdit()
        self.dev_target_input.setPlaceholderText("ntfy topic name, or IP:port for Android")
        add_form.addRow("Topic / IP:Port:", self.dev_target_input)
        dlayout.addLayout(add_form)

        add_btn = QPushButton("+ Add Device")
        add_btn.setObjectName("primaryBtn")
        add_btn.clicked.connect(self._add_device)
        dlayout.addWidget(add_btn)

        self.dev_msg_lbl = QLabel("")
        self.dev_msg_lbl.setWordWrap(True)
        self.dev_msg_lbl.setStyleSheet("font-size: 11px; color: #FFB63E;")
        dlayout.addWidget(self.dev_msg_lbl)
        dlayout.addStretch()

        self._refresh_devices_ui()
        tabs.addTab(devices_tab, "Devices")

        # Footer buttons.
        btns = QHBoxLayout()
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("Save Settings")
        save_btn.setObjectName("primaryBtn")
        save_btn.clicked.connect(self._save)
        btns.addStretch()
        btns.addWidget(cancel_btn)
        btns.addWidget(save_btn)
        root.addLayout(btns)

    def _refresh_devices_ui(self) -> None:
        while self.device_list_box.count():
            item = self.device_list_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        devs = self._device_store.list_devices()
        if not devs:
            empty = QLabel("No devices saved yet.")
            empty.setStyleSheet("color: #7D685E; font-size: 11px;")
            self.device_list_box.addWidget(empty)
            return
        for d in devs:
            row = QWidget()
            rl = QHBoxLayout(row)
            rl.setContentsMargins(6, 4, 6, 4)
            target_part = f" — {d.target}" if d.target else ""
            lbl = QLabel(f"<b>{d.name}</b> <span style='color:#9C8175;'>[{d.device_type}]{target_part}</span>")
            lbl.setStyleSheet("font-size: 11px;")
            rl.addWidget(lbl, stretch=1)
            rm_btn = QPushButton("Remove")
            rm_btn.setStyleSheet("padding: 3px 8px; font-size: 10px;")
            rm_btn.clicked.connect(lambda _=False, nm=d.name: self._remove_device(nm))
            rl.addWidget(rm_btn)
            self.device_list_box.addWidget(row)

    def _add_device(self) -> None:
        dtype = str(self.dev_type_combo.currentData() or "iphone_ntfy")
        name = self.dev_name_input.text().strip()
        target = self.dev_target_input.text().strip()
        ok, msg = self._device_store.add_device(name=name, device_type=dtype, target=target)
        color = "#34D399" if ok else "#FF6842"
        self.dev_msg_lbl.setText(f"<span style='color:{color};'>{msg}</span>")
        if ok:
            self.dev_name_input.clear()
            self.dev_target_input.clear()
            self._refresh_devices_ui()

    def _remove_device(self, name: str) -> None:
        self._device_store.remove_device(name)
        self.dev_msg_lbl.setText(f"Removed '{name}'.")
        self._refresh_devices_ui()

    def _apply_voice_preview_values(self) -> None:
        self.config.voice.enabled = self.voice_enabled.isChecked()
        self.config.voice.preferred_voice = str(self.voice_combo.currentData() or "")
        self.config.voice.effect_intensity = self.intensity_slider.value() / 100.0
        self.config.voice.pitch_semitones = self.pitch_slider.value() / 10.0
        self.config.voice.rate_wpm = self.rate_slider.value()

    def _test_voice(self) -> None:
        self._apply_voice_preview_values()
        sample = "I am GRAVIX-7. All authorized systems are online and awaiting your command."
        threading.Thread(target=self.voice_engine.speak, args=(sample,), daemon=True).start()

    def _test_ai(self) -> None:
        key = self.gemini_key.text().strip()
        model = self.gemini_model.currentText().strip() or DEFAULT_GEMINI_MODEL
        self.test_ai_btn.setEnabled(False)
        self.test_ai_lbl.setText("Testing connection…")

        def run_check() -> None:
            ok, msg = test_gemini_connection(key, model)
            color = "#34D399" if ok else "#FF6842"
            from PyQt6.QtCore import QTimer

            QTimer.singleShot(
                0,
                lambda: (
                    self.test_ai_btn.setEnabled(True),
                    self.test_ai_lbl.setText(f"<span style='color:{color};'>{msg}</span>"),
                ),
            )

        threading.Thread(target=run_check, daemon=True).start()

    def _save(self) -> None:
        self._apply_voice_preview_values()
        self.config.brain.provider = str(self.provider_combo.currentData() or "offline")
        self.config.brain.gemini_api_key = self.gemini_key.text().strip()
        self.config.brain.gemini_model = self.gemini_model.currentText().strip() or DEFAULT_GEMINI_MODEL
        self.config.orb_style = str(self.orb_style_combo.currentData() or "eclipse")
        self.config.brain.openai_base_url = self.openai_url.text().strip() or "https://api.openai.com/v1"
        self.config.brain.openai_api_key = self.openai_key.text().strip()
        self.config.brain.openai_model = self.openai_model.text().strip() or "gpt-4o-mini"
        self.config.confirm_sensitive_actions = self.confirm_cb.isChecked()
        self.config.save()
        self.accept()
