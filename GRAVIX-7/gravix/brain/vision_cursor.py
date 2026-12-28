"""Real-time Gemini Vision screen-element locator for smooth Skyfall-style cursor actions."""

from __future__ import annotations

import json
import re
from typing import Optional, Tuple

from gravix.config import AppConfig


def locate_element_on_screen(
    config: AppConfig,
    screenshot_png: bytes,
    target_description: str,
    screen_w: int,
    screen_h: int,
) -> Optional[Tuple[int, int, str]]:
    """Ask Gemini Vision for the exact (x, y) pixel center of a UI element on screen.

    Returns (pixel_x, pixel_y, short_label) or None if unavailable / not found.
    """
    if config.effective_provider() != "gemini" or not screenshot_png:
        return None
    try:
        from google import genai  # type: ignore
        from google.genai import types  # type: ignore

        client = genai.Client(api_key=config.brain.gemini_api_key.strip())
        prompt = (
            f"Locate the exact center of this UI element on the desktop screenshot: "
            f"\"{target_description}\".\n"
            f"Reply ONLY with valid JSON (no markdown): "
            f"{{\"found\": true, \"x\": 0-1000, \"y\": 0-1000, \"label\": \"short 2-3 word label\"}} "
            f"where x and y are normalized 0..1000 coordinates relative to image width/height. "
            f"If not clearly visible, reply {{\"found\": false}}."
        )
        for model in (config.brain.gemini_model, "gemini-3.1-flash-lite", "gemini-3.5-flash-lite"):
            if not model:
                continue
            try:
                resp = client.models.generate_content(
                    model=model,
                    contents=[
                        types.Part.from_bytes(data=screenshot_png, mime_type="image/png"),
                        types.Part(text=prompt),
                    ],
                    config=types.GenerateContentConfig(
                        temperature=0.0,
                        http_options=types.HttpOptions(timeout=15000),
                    ),
                )
                raw = (getattr(resp, "text", None) or "").strip()
                m = re.search(r"\{[\s\S]*\}", raw)
                if not m:
                    continue
                data = json.loads(m.group(0))
                if not data.get("found"):
                    return None
                nx = max(0.0, min(1000.0, float(data["x"]))) / 1000.0
                ny = max(0.0, min(1000.0, float(data["y"]))) / 1000.0
                px = int(nx * screen_w)
                py = int(ny * screen_h)
                lbl = str(data.get("label") or target_description[:20]).strip()[:26]
                return px, py, lbl
            except Exception:
                continue
    except Exception:
        return None
    return None
