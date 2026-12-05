"""Gemini image generation provider ("Nano Banana").

Generates the whole card-news frame with a Gemini image model instead of drawing it
with Pillow. Selected through ``IMAGE_PROVIDER=gemini`` (see ``studio/config.py``).

The client reads ``GEMINI_API_KEY`` from the environment, so no key is ever kept
in the repository.
"""

import os
from typing import List

from .config import GEMINI_IMAGE_MODEL


def _extract_image_bytes(response):
    """Return the first inline image payload of a ``generate_content`` response."""
    for candidate in getattr(response, "candidates", None) or []:
        content = getattr(candidate, "content", None)
        for part in getattr(content, "parts", None) or []:
            inline = getattr(part, "inline_data", None)
            if inline is not None and getattr(inline, "data", None):
                return part
    # Some SDK responses expose parts at the top level.
    for part in getattr(response, "parts", None) or []:
        inline = getattr(part, "inline_data", None)
        if inline is not None and getattr(inline, "data", None):
            return part
    return None


def generate_card_with_gemini(
    *,
    topbar_title: str,
    lines: List[str],
    out_png: str,
    w: int = 1080,
    h: int = 1920,
) -> str:
    """Render a 9:16 card-news image with Gemini and save it to ``out_png``.

    Raises ``RuntimeError`` when the API key is missing or the model returns no image,
    so the caller can fall back or surface a clear error instead of writing a broken file.
    """
    if not os.getenv("GEMINI_API_KEY"):
        raise RuntimeError(
            "IMAGE_PROVIDER=gemini requires GEMINI_API_KEY in the environment (.env)."
        )

    try:
        from google import genai
    except ImportError as exc:  # pragma: no cover - dependency hint
        raise RuntimeError(
            "google-genai is not installed. Run: pip install -r requirements.txt"
        ) from exc

    os.makedirs(os.path.dirname(out_png) or ".", exist_ok=True)
    safe_lines = (list(lines) + ["", "", ""])[:3]

    prompt = "\n".join(
        [
            f"Create a clean vertical 9:16 card news image, exactly {w}x{h} pixels.",
            "Design rules:",
            f"- White background, flat and modern. No gradients, no photos, no shadows.",
            f"- Top bar: solid blue (#3D85F7), height about 120 px, with the title "
            f"'{topbar_title}' centred in white bold type.",
            "- Below the top bar, three Korean text lines, left aligned with generous margins.",
            "- The three lines must be rendered exactly as written, keeping Korean punctuation:",
            f"  1) {safe_lines[0]}",
            f"  2) {safe_lines[1]}",
            f"  3) {safe_lines[2]}",
            "- Line 1 is the bold headline; lines 2 and 3 use a slightly smaller, readable weight.",
            "- Do not add extra text, watermarks, logos, icons or decorative shapes.",
            "- The result should read like a YouTube Shorts news card: big, legible, uncluttered.",
        ]
    )

    client = genai.Client()
    response = client.models.generate_content(model=GEMINI_IMAGE_MODEL, contents=[prompt])

    part = _extract_image_bytes(response)
    if part is None:
        raise RuntimeError("Gemini image generation returned no image data.")

    image = part.as_image()
    image.save(out_png)
    return out_png
