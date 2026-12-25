"""Run `python -m morning_paper` for the app, or `python -m morning_paper sample FOLDER` for sample pages."""
import base64
import logging
import os
import sys
import threading
from pathlib import Path

from .config import Secrets
from .picture import png
from .press import Press
from .render import THEMES, html
from .sample import sample_edition


def write_samples(folder):
    folder.mkdir(parents=True, exist_ok=True)
    picture = "data:image/png;base64," + base64.b64encode(png("clear")).decode()
    for theme in THEMES:
        (folder / f"sample-{theme}.html").write_text(html(sample_edition(), theme, picture), encoding="utf-8")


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
