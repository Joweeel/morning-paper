import json

import pytest

from morning_paper import render
from morning_paper.config import Settings, load
from morning_paper.look import ACCENTS, FONT_DIR, FONT_FILES, FONTS, SIZES, THEMES, contrast, look
from morning_paper.sample import sample_edition


@pytest.mark.parametrize("theme", THEMES)
def test_text_can_be_read_in_every_theme_with_any_accent(theme):
    for accent in [*ACCENTS, "#ffff00", "#ffffff", "#000000", "#00ff00", "#808080"]:
        c = look(Settings(theme=theme, accent=accent))
        assert contrast(c["accent"], c["paper"]) >= 4.5
    assert contrast(c["ink"], c["paper"]) >= 10 and contrast(c["soft"], c["paper"]) >= 4.5 and contrast(c["soft"], c["bg"]) >= 4.5


@pytest.mark.parametrize("font", FONTS)
def test_every_font_choice_renders_and_fits_in_an_email(font):
    for size in SIZES:
        page = render.html(sample_edition(), Settings(font=font, text_size=size), "p.png")
        assert "PACKAGE HELD" in page and "@font-face" not in page and len(page.encode()) < 100_000


def test_headline_capitals_can_be_turned_off():
    assert "Package held" in render.html(sample_edition(), Settings(caps=False), "p.png")


def test_every_font_file_ships_with_a_license():
    for name in FONT_FILES:
        assert (FONT_DIR / f"{name}.woff2").exists() and (FONT_DIR / f"{name.removesuffix('-italic')}.LICENSE").exists()


def test_settings_saved_before_the_look_options_still_work(tmp_path):
    (tmp_path / "s.json").write_text(json.dumps({"title": "Old", "theme": "dark"}), encoding="utf-8")
    s = load(tmp_path / "s.json")
    assert s.theme == "dark" and s.font in FONTS and s.caps
