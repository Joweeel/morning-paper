"""Stores settings and issues, and prints an issue at each chosen time."""
import json
import logging
import re
import threading
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from . import config, edition, mailer
from .picture import themed_png
from .render import picture_kind

log = logging.getLogger(__name__)


class Press:
    def __init__(self, data_dir, secrets):
        self.settings_file = Path(data_dir) / "settings.json"
        self.issues = Path(data_dir) / "issues"
        self.secrets = secrets
        self.lock = threading.Lock()
        self.last_check = None  # when the clock last ran, so /health can tell if it stopped

    @property
    def settings(self):
        """None until the settings page has been saved once."""
        return config.load(self.settings_file)

    def save_settings(self, settings):
        config.save(self.settings_file, settings)

    def ids(self):
        """Newest first. An id is a date and a time, such as 2026-12-25-0830. Older versions used only the date."""
        return sorted((p.stem for p in self.issues.glob("*.json")), reverse=True)

    def issue(self, name):
        try:
            if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(-[0-9]{4})?", name):
                return None
            return {"id": name, **json.loads((self.issues / f"{name}.json").read_text(encoding="utf-8"))}
        except FileNotFoundError:
            return None

    def local_time(self):
        return datetime.now(timezone.utc).astimezone(ZoneInfo(self.settings.timezone))

    @staticmethod
    def _due(settings, now):
        """The latest printing time that has passed today, or None before the first one."""
        return max((t for t in settings.times if t <= now.strftime("%H:%M")), default=None)

    def print_issue(self, now, deliver=False):
        """Builds and saves the issue for the latest printing time. Printing it twice replaces it."""
        with self.lock:
            settings, today = self.settings, now.date().isoformat()
            due = self._due(settings, now)
            name = f"{today}-{(due or '00:00').replace(':', '')}"
            ids = self.ids()
            before = next((i for i in ids if i < name), None)
            last = self.issue(before) if before else None  # count on from it, as older issues may be deleted
            number = last["number"] + 1 if last else 1
            volume = last["volume"] + now.year - date.fromisoformat(last["date"]).year if last else 1
            issue = edition.build(settings, self.secrets, now, number=number, volume=volume, last=self.issue(name) or last)
            issue.update(id=name, time=due or now.strftime("%H:%M"))
            path = self.issues / f"{name}.json"
            config.write_json(path, issue)
            if deliver and settings.email_on:
                try:
                    mailer.send(self.secrets, mailer.message(issue, settings, self.secrets.smtp_user, settings.email_to, themed_png(picture_kind(issue), settings.theme)))
                except Exception as error:
                    log.warning("Email delivery failed: %s", type(error).__name__)
                    issue["missing"].append("The email copy could not be sent")
                    config.write_json(path, issue)
            return issue

    def _delete_old(self, settings, now):
        if settings.keep_days:
            oldest = (now.date() - timedelta(days=settings.keep_days)).isoformat()
            for name in self.ids():
                if name < oldest:
                    (self.issues / f"{name}.json").unlink(missing_ok=True)

    def healthy(self):
        """False if the clock has been stuck for 15 minutes. Printing itself can take a few."""
        return self.last_check is None or time.monotonic() - self.last_check < 900

    def tick(self, now):
        """Prints the latest issue that is due. Returns True if it printed. Ones missed while the server was off are skipped."""
        settings = self.settings
        due = self._due(settings, now) if settings else None
        today = now.date().isoformat()
        if not due or self.issue(f"{today}-{due.replace(':', '')}"):
            return False
        if due == settings.times[0] and self.issue(today):  # an older version already printed this morning
            return False
        self.print_issue(now, deliver=True)
        self._delete_old(settings, now)
        return True

    def run(self):
        while True:
            self.last_check = time.monotonic()
            try:
                if self.settings:
                    self.tick(self.local_time())
            except Exception as error:
                log.error("The press stopped: %s", type(error).__name__)
            time.sleep(30)
