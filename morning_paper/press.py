"""Stores settings and issues, and prints one issue a day at the chosen time."""
import json
import logging
import threading
import time
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import config, edition, mailer
from .picture import png
from .render import picture_kind

log = logging.getLogger(__name__)


class Press:
    def __init__(self, data_dir, secrets):
        self.settings_file = Path(data_dir) / "settings.json"
        self.issues = Path(data_dir) / "issues"
        self.secrets = secrets
        self.lock = threading.Lock()

    @property
    def settings(self):
        """None until the settings page has been saved once."""
        return config.load(self.settings_file)

    def save_settings(self, settings):
        config.save(self.settings_file, settings)

    def dates(self):
        return sorted((p.stem for p in self.issues.glob("*.json")), reverse=True)

    def issue(self, day):
        try:
            name = date.fromisoformat(day).isoformat()
            return json.loads((self.issues / f"{name}.json").read_text(encoding="utf-8"))
        except (ValueError, FileNotFoundError):
            return None

    def local_time(self):
        return datetime.now(timezone.utc).astimezone(ZoneInfo(self.settings.timezone))

    def print_issue(self, now, deliver=False):
        """Builds and saves the issue for `now`. Printing twice in a day replaces that day's issue."""
        with self.lock:
            settings, today = self.settings, now.date().isoformat()
            earlier = [d for d in self.dates() if d < today]
            volume = now.year - date.fromisoformat(earlier[-1]).year + 1 if earlier else 1
            issue = edition.build(settings, self.secrets, now, number=len(earlier) + 1, volume=volume)
            path = self.issues / f"{today}.json"
            config.write_json(path, issue)
            if deliver and settings.email_on:
                try:
                    mailer.send(self.secrets, mailer.message(issue, settings.theme, self.secrets.smtp_user, settings.email_to, png(picture_kind(issue))))
                except Exception as error:
                    log.warning("Email delivery failed: %s", type(error).__name__)
                    issue["missing"].append("The email copy could not be sent")
                    config.write_json(path, issue)
            return issue

    def tick(self, now):
        """Prints today's issue if it is due. Returns True if it printed."""
        settings = self.settings
        if not settings or now.strftime("%H:%M") < settings.time or self.issue(now.date().isoformat()):
            return False
        self.print_issue(now, deliver=True)
        return True

    def run(self):
        while True:
            try:
                if self.settings:
                    self.tick(self.local_time())
            except Exception as error:
                log.error("The press stopped: %s", type(error).__name__)
            time.sleep(30)
