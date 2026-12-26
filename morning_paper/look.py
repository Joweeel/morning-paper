"""Turns the look settings into the colors and fonts used by the paper, the web pages and the picture."""
import re
from pathlib import Path

from markupsafe import Markup

THEMES = {
    "light": dict(name="Newsprint", bg="#e9e5db", paper="#faf7ef", ink="#1a1916", soft="#5f5a50", hair="#c9c2b2"),
    "white": dict(name="Bright white", bg="#eceef0", paper="#ffffff", ink="#15181c", soft="#59616b", hair="#d3d8de"),
    "salmon": dict(name="Salmon", bg="#f2dcc8", paper="#fff1e5", ink="#241c18", soft="#66574c", hair="#dfc5b0"),
    "dark": dict(name="Dark", bg="#141413", paper="#1f1f1e", ink="#f2f0e9", soft="#a5a299", hair="#4a4944"),
    "midnight": dict(name="Midnight blue", bg="#0d1420", paper="#152033", ink="#eaf0f8", soft="#9fadc0", hair="#384860"),
}
GEORGIA = "Georgia,'Times New Roman',Times,serif"
SOURCE = f"'Source Serif 4',{GEORGIA}"
FRANKLIN = "'Libre Franklin','Helvetica Neue',Arial,sans-serif"
# Each choice has a font for headlines, for reading and for small labels.
FONTS = {
    "broadsheet": dict(name="Broadsheet", about="Playfair Display and Source Serif", head=f"'Playfair Display',{GEORGIA}", body=SOURCE, small=FRANKLIN),
    "classic": dict(name="Classic", about="Georgia", head=GEORGIA, body=GEORGIA, small=GEORGIA),
    "modern": dict(name="Modern", about="Libre Franklin and Source Serif", head=FRANKLIN, body=SOURCE, small=FRANKLIN),
    "clean": dict(name="Clean", about="Libre Franklin", head=FRANKLIN, body=FRANKLIN, small=FRANKLIN),
}
NAMEPLATES = {"match": "Same as the headlines", "oldenglish": "Old English"}
SIZES = {"small": ("Small", .92), "normal": ("Normal", 1), "large": ("Large", 1.15)}
ACCENTS = {"#9b2226": "Press red", "#1f4e79": "Ink blue", "#2d6a4f": "Forest green", "#7b4b94": "Plum", "#a65300": "Copper", "#1a1916": "Black"}

FONT_DIR = Path(__file__).parent / "fonts"
FONT_FILES = {  # file name: (family, weights, style)
    "playfair": ("Playfair Display", "400 900", "normal"),
    "source-serif": ("Source Serif 4", "200 900", "normal"),
    "source-serif-italic": ("Source Serif 4", "200 900", "italic"),
    "franklin": ("Libre Franklin", "100 900", "normal"),
    "oldenglish": ("UnifrakturCook", "700", "normal"),
}


def is_color(text):
    return bool(re.fullmatch(r"#[0-9a-f]{6}", text))


def rgb(color):
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def _light(color):
    parts = [v / 255 for v in rgb(color)]
    r, g, b = (v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in parts)
    return .2126 * r + .7152 * g + .0722 * b


def contrast(a, b):
    """From 1 (same) to 21 (black on white). Small text needs at least 4.5."""
    high, low = sorted((_light(a), _light(b)), reverse=True)
    return (high + .05) / (low + .05)


def readable(color, paper, ink):
    """Moves a color toward the ink color until small text in it can be read on the paper."""
    for step in range(21):
        mixed = "#" + "".join(f"{round(a + (b - a) * step / 20):02x}" for a, b in zip(rgb(color), rgb(ink)))
        if contrast(mixed, paper) >= 4.5:
            return mixed
    return ink


def look(s):
    theme, font = THEMES[s.theme], FONTS[s.font]
    old = s.nameplate == "oldenglish"
    return {**theme, "rule": theme["ink"], "up": readable("#2f7d32", theme["paper"], theme["ink"]), "down": readable("#c0392b", theme["paper"], theme["ink"]),
            "accent": readable(s.accent, theme["paper"], theme["ink"]),
            "scheme": "dark" if _light(theme["paper"]) < .2 else "light",
            "head": Markup(font["head"]), "body": Markup(font["body"]), "small": Markup(font["small"]),
            "plate": Markup(f"'UnifrakturCook',{GEORGIA}" if old else font["head"]), "old": old,
            "scale": SIZES[s.text_size][1], "caps": s.caps}


def font_css(address=lambda name: f"/font/{name}.woff2"):
    """Browsers only download the fonts a page really uses."""
    return Markup("\n".join(
        f"@font-face {{ font-family:'{family}'; font-weight:{weight}; font-style:{style}; font-display:swap; src:url('{address(file)}') format('woff2'); }}"
        for file, (family, weight, style) in FONT_FILES.items()))
