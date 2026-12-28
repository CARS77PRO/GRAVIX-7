"""Core unit tests for GRAVIX-7 (config, permissions, DSP effect, parser, tool gates)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import numpy as np

from gravix.brain.agent import prepare_for_speech
from gravix.brain.offline_parser import parse_offline_command
from gravix.vision.hand_tracker import (
    compare_handprints,
    compute_hand_openness_scale,
    extract_handprint_vector,
    is_pinch_gesture,
)
from gravix.config import AppConfig
from gravix.logger import AuditLogger
from gravix.tools.registry import ToolRegistry, ToolResult, ToolSpec
from gravix.voice.dsp import apply_cybernetic_effect


class TestGravixCore(unittest.TestCase):
    def test_config_roundtrip_and_fallback_provider(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.json"
            cfg = AppConfig()
            cfg.consent_accepted = True
            cfg.voice.effect_intensity = 0.8
            cfg.brain.provider = "gemini"
            cfg.brain.gemini_api_key = ""
            cfg.save(path)

            loaded = AppConfig.load(path)
            self.assertTrue(loaded.consent_accepted)
            self.assertAlmostEqual(loaded.voice.effect_intensity, 0.8)
            # Missing Gemini key safely falls back to offline parser.
            self.assertEqual(loaded.effective_provider(), "offline")

            # Local Ollama endpoint works without an API key.
            loaded.brain.provider = "openai_compatible"
            loaded.brain.openai_base_url = "http://localhost:11434/v1"
            self.assertEqual(loaded.effective_provider(), "openai_compatible")

    def test_dsp_metallic_effect_valid_output(self) -> None:
        sr = 24000
        t = np.linspace(0, 0.5, int(sr * 0.5), endpoint=False, dtype=np.float32)
        tone = 0.5 * np.sin(2.0 * np.pi * 180.0 * t)
        processed = apply_cybernetic_effect(tone, sr, intensity=0.7, pitch_semitones=-2.8)
        self.assertGreater(len(processed), len(tone))
        self.assertTrue(np.isfinite(processed).all())
        self.assertLessEqual(float(np.max(np.abs(processed))), 1.0)

    def test_offline_parser_commands(self) -> None:
        c1 = parse_offline_command("Hey GRAVIX-7, open VS Code")
        self.assertEqual(c1.tool_name, "open_app")
        self.assertEqual(c1.arguments["app_name"], "VS Code")

        c2 = parse_offline_command("set volume to 45")
        self.assertEqual(c2.tool_name, "set_volume")
        self.assertEqual(c2.arguments["level"], 45)

        c3 = parse_offline_command("search YouTube for robotics")
        self.assertEqual(c3.tool_name, "web_search")
        self.assertEqual(c3.arguments["engine"], "youtube")

        c4 = parse_offline_command("system status")
        self.assertEqual(c4.tool_name, "get_system_status")

        c5 = parse_offline_command("run command ls -la")
        self.assertEqual(c5.tool_name, "run_shell_command")

        c6 = parse_offline_command("open youtube on opera")
        self.assertEqual(c6.tool_name, "open_url")
        self.assertEqual(c6.arguments["url"], "youtube")
        self.assertEqual(c6.arguments["browser"], "opera")

        c7 = parse_offline_command("what is 7 x 7")
        self.assertEqual(c7.tool_name, "calculate_expression")
        self.assertEqual(c7.arguments["expression"], "7 x 7")

        c8 = parse_offline_command("open youtube on my phone")
        self.assertEqual(c8.tool_name, "open_app_on_phone")
        self.assertEqual(c8.arguments["app_name"], "youtube")

        c9 = parse_offline_command("unlock my phone")
        self.assertEqual(c9.tool_name, "wake_or_lock_phone")
        self.assertEqual(c9.arguments["action"], "wake")

        c10 = parse_offline_command("list paired devices")
        self.assertEqual(c10.tool_name, "list_paired_devices")

        c11 = parse_offline_command("open Spotify on web and play any song")
        self.assertEqual(c11.tool_name, "play_music_on_web")
        self.assertEqual(c11.arguments["platform"], "spotify")
        self.assertEqual(c11.arguments["query"], "top hits")

        c12 = parse_offline_command("play Blinding Lights on Spotify")
        self.assertEqual(c12.tool_name, "play_music_on_web")
        self.assertEqual(c12.arguments["query"], "Blinding Lights")

    def test_handprint_signature_and_gestures(self) -> None:
        from types import SimpleNamespace

        def make_hand(spread: float = 1.0, pinch_dist: float = 0.25, scale: float = 1.0):
            pts = [SimpleNamespace(x=0.5, y=0.8, z=0.0)]  # 0 wrist
            # 1..4 thumb
            pts += [
                SimpleNamespace(x=0.5 - 0.06 * scale, y=0.72, z=0.0),
                SimpleNamespace(x=0.5 - 0.11 * scale, y=0.64, z=0.0),
                SimpleNamespace(x=0.5 - 0.14 * scale, y=0.56, z=0.0),
                SimpleNamespace(x=0.5 - pinch_dist * scale * 0.5, y=0.45, z=0.0),
            ]
            # 5..8 index
            pts += [
                SimpleNamespace(x=0.5 - 0.04 * scale, y=0.58, z=0.0),
                SimpleNamespace(x=0.5 - 0.04 * scale, y=0.50, z=0.0),
                SimpleNamespace(x=0.5 - 0.04 * scale, y=0.43, z=0.0),
                SimpleNamespace(x=0.5 + pinch_dist * scale * 0.5, y=0.45 - 0.05 * spread, z=0.0),
            ]
            # 9..12 middle, 13..16 ring, 17..20 pinky
            for fi, xoff in enumerate((0.0, 0.05, 0.10)):
                bx = 0.5 + xoff * scale
                pts += [
                    SimpleNamespace(x=bx, y=0.57, z=0.0),
                    SimpleNamespace(x=bx, y=0.47, z=0.0),
                    SimpleNamespace(x=bx, y=0.39 - 0.04 * spread, z=0.0),
                    SimpleNamespace(x=bx, y=0.32 - 0.08 * spread, z=0.0),
                ]
            return pts

        h1 = make_hand(spread=1.0, pinch_dist=0.25, scale=1.0)
        h1_far = make_hand(spread=1.0, pinch_dist=0.25, scale=1.35)
        v1 = extract_handprint_vector(h1)
        v1_far = extract_handprint_vector(h1_far)
        self.assertIsNotNone(v1)
        self.assertIsNotNone(v1_far)
        self.assertGreater(compare_handprints(v1, v1_far), 0.78)

        s_open = compute_hand_openness_scale(make_hand(spread=1.3, pinch_dist=0.42))
        s_closed = compute_hand_openness_scale(make_hand(spread=0.0, pinch_dist=0.02))
        self.assertGreater(s_open, s_closed)

        pinched, _ = is_pinch_gesture(make_hand(spread=0.1, pinch_dist=0.02))
        open_p, _ = is_pinch_gesture(make_hand(spread=1.0, pinch_dist=0.30))
        self.assertTrue(pinched)
        self.assertFalse(open_p)

    def test_speech_cleaner_strips_markdown_and_code(self) -> None:
        raw = "**Here is how:**\n- Use `python3 main.py`\n```python\nprint('hi')\n```\nVisit https://example.com for more."
        spoken = prepare_for_speech(raw)
        self.assertNotIn("**", spoken)
        self.assertNotIn("```", spoken)
        self.assertNotIn("https://", spoken)
        self.assertIn("python3 main.py", spoken)

    def test_multi_device_store_requires_name_for_second_device(self) -> None:
        from gravix.tools.device_store import DeviceStore

        with tempfile.TemporaryDirectory() as tmp:
            store = DeviceStore(Path(tmp) / "devices.json")
            # 1st device gets a default name if omitted.
            ok1, _ = store.add_device("", "iphone_ntfy", "my-private-topic")
            self.assertTrue(ok1)
            # 2nd device MUST have a custom name!
            ok2, msg2 = store.add_device("", "android_adb", "192.168.1.50:5555")
            self.assertFalse(ok2)
            self.assertIn("unique name", msg2.lower())
            # Providing a custom name succeeds.
            ok3, _ = store.add_device("Work Android", "android_adb", "192.168.1.50:5555")
            self.assertTrue(ok3)
            self.assertEqual(len(store.list_devices()), 2)
            self.assertIsNotNone(store.find_by_name("work"))
            self.assertTrue(store.remove_device("Work Android"))
            self.assertEqual(len(store.list_devices()), 1)

    def test_permission_gates_enforce_consent_and_confirmation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            log = AuditLogger(Path(tmp) / "audit.jsonl")
            cfg = AppConfig(consent_accepted=False)
            called = {"count": 0}

            def dummy_action(command: str) -> ToolResult:
                called["count"] += 1
                return ToolResult(ok=True, message=f"ran {command}")

            reg = ToolRegistry(cfg, log, confirm_callback=lambda *_: False)
            reg.register(
                ToolSpec(
                    name="run_shell_command",
                    description="Shell test",
                    capability="shell",
                    risk="critical",
                    parameters={"type": "object", "properties": {"command": {"type": "string"}}},
                    handler=dummy_action,
                )
            )

            # 1. Blocked before consent.
            res1 = reg.execute("run_shell_command", {"command": "echo hi"})
            self.assertTrue(res1.denied)
            self.assertEqual(called["count"], 0)

            # 2. Blocked when capability toggle is OFF.
            cfg.consent_accepted = True
            cfg.capabilities["shell"] = False
            res2 = reg.execute("run_shell_command", {"command": "echo hi"})
            self.assertTrue(res2.denied)
            self.assertEqual(called["count"], 0)

            # 3. Blocked when user denies confirmation prompt.
            cfg.capabilities["shell"] = True
            res3 = reg.execute("run_shell_command", {"command": "echo hi"})
            self.assertTrue(res3.denied)
            self.assertEqual(called["count"], 0)

            # 4. Allowed only when consent=True, toggle=True, AND user approves.
            reg.confirm_callback = lambda *_: True
            res4 = reg.execute("run_shell_command", {"command": "echo hi"})
            self.assertTrue(res4.ok)
            self.assertEqual(called["count"], 1)


if __name__ == "__main__":
    unittest.main()
