"""Run `python -m morning_paper` for the app, or `python -m morning_paper sample FOLDER` for sample pages."""
import base64
import logging
import os
import sys
import threading
from pathlib import Path

from .config import Secrets, Settings
from .look import FONT_DIR, THEMES, font_css
from .picture import themed_png
from .press import Press
from .render import html
from .sample import sample_edition


def write_samples(folder):
    folder.mkdir(parents=True, exist_ok=True)
    data = lambda kind, content: f"data:{kind};base64," + base64.b64encode(content).decode()
    fonts = font_css(lambda name: data("font/woff2", (FONT_DIR / f"{name}.woff2").read_bytes()))
    for theme in THEMES:
        page = html(sample_edition(), Settings(theme=theme), data("image/png", themed_png("clear", theme)), fonts=fonts)
        (folder / f"sample-{theme}.html").write_text(page, encoding="utf-8")


def main():
    if sys.argv[1:2] == ["sample"]:
        return write_samples(Path(sys.argv[2] if len(sys.argv) > 2 else "samples"))
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    from waitress import serve

    from .web import create_app
    press = Press(os.environ.get("DATA_DIR", "data"), Secrets.from_env(os.environ))
    app = create_app(press)
    threading.Thread(target=press.run, daemon=True).start()
    serve(app, host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT", 8080)), threads=4, ident=None)


main()
