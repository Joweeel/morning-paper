"""The website: today's paper, the archive and the settings page."""
import hmac
import secrets as random
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from flask import Flask, Response, abort, redirect, render_template, request

from . import render, sources
from .config import KEEP_CHOICES, MAX_FEEDS, Settings, validate
from .picture import KINDS, png

MIN_PASSWORD = 8
MAX_WRONG, LOCK_SECONDS = 10, 300


class Guesses:
    """Counts wrong passwords from each address, to stop programs that guess them."""

    def __init__(self, clock=time.monotonic):
        self.clock, self.wrong, self.lock = clock, {}, threading.Lock()

    def _recent(self, address):
        return [t for t in self.wrong.get(address, []) if self.clock() - t < LOCK_SECONDS]

    def blocked(self, address):
        with self.lock:
            return len(self._recent(address)) >= MAX_WRONG

    def add(self, address):
        with self.lock:
            self.wrong[address] = self._recent(address) + [self.clock()]
            if len(self.wrong) > 1000:  # forget addresses that have gone quiet
                self.wrong = {a: self._recent(a) for a in self.wrong if self._recent(a)}


def create_app(press):
    if not press.secrets.password:
        raise SystemExit("Set PAPER_PASSWORD in .env first. The paper can contain private mail.")
    if len(press.secrets.password) < MIN_PASSWORD:
        raise SystemExit(f"PAPER_PASSWORD is too short. Use at least {MIN_PASSWORD} characters.")
    app, guesses = Flask(__name__), Guesses()
    app.config["MAX_CONTENT_LENGTH"] = 64_000
    token = random.token_urlsafe(32)

    @app.before_request
    def guard():
        if request.path == "/health":
            return None
        address = request.remote_addr or ""
        if guesses.blocked(address):
            return Response("Too many wrong passwords. Wait five minutes and try again.", 429, {"Retry-After": str(LOCK_SECONDS)})
        given = (request.authorization.password or "") if request.authorization else ""
        if not hmac.compare_digest(given.encode(), press.secrets.password.encode()):
            if given:  # browsers always ask once without a password
                guesses.add(address)
            return Response("Enter any user name and the password from PAPER_PASSWORD.", 401, {"WWW-Authenticate": 'Basic realm="Morning Paper"'})
        # The page token stops other websites from submitting these forms for you.
        if request.method == "POST" and not hmac.compare_digest(request.form.get("token", "").encode(), token.encode()):
            abort(400, "This page is out of date. Go back, reload it and try again.")

    @app.after_request
    def headers(response):
        response.headers["Content-Security-Policy"] = ("default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; "
                                                       "form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        return response

    def page(name, status=200, **values):
        theme = render.THEMES[(press.settings or Settings()).theme]
        return render_template(name, c=theme, token=token, ready=press.settings is not None, **values), status

    def paper(issue):
        theme = press.settings.theme if press.settings else "light"
        nav = render_template("nav.html", c=render.THEMES[theme], token=token, ready=True)
        return render.html(issue, theme, f"/picture/{render.picture_kind(issue)}.png", nav)

    def settings_page(settings, errors=(), status=200, saved=False):
        feeds = settings.feeds + [{"name": "", "url": ""}] * (MAX_FEEDS - len(settings.feeds))
        return page("settings.html", status, s=settings, feeds=feeds, errors=errors, saved=saved, k=press.secrets, keep=KEEP_CHOICES)

    @app.get("/health")
    def health():
        return ("ok", 200) if press.healthy() else ("the clock has stopped", 503)

    @app.get("/")
    def today():
        if not press.settings:
            return redirect("/settings")
        dates = press.dates()
        return paper(press.issue(dates[0])) if dates else page("empty.html", time=press.settings.time)

    @app.get("/issue/<day>")
    def issue(day):
        found = press.issue(day)
        return paper(found) if found else abort(404)

    @app.get("/archive")
    def archive():
        issues = [press.issue(d) for d in press.dates()]
        return page("archive.html", issues=[(i, render.long_date(i["date"])) for i in issues])

    @app.get("/picture/<kind>.png")
    def picture(kind):
        return Response(png(kind), mimetype="image/png") if kind in KINDS else abort(404)

    @app.route("/settings", methods=["GET", "POST"])
    def settings():
        if request.method == "GET":
            return settings_page(press.settings or Settings())
        new, errors = validate(request.form)
        if errors:
            return settings_page(new, errors, 400)
        # A missing key turns off only the option that needs it. Everything else is still saved.
        notes = []
        if new.writer == "claude" and not press.secrets.anthropic_key:
            new = replace(new, writer="none")
            notes.append("Claude summaries are still off. They need ANTHROPIC_API_KEY in the .env file.")
        if new.writer == "other" and not press.secrets.ai_ready:
            new = replace(new, writer="none")
            notes.append("Free or other AI is still off. It needs AI_API_KEY in the .env file.")
        if new.email_on and not (press.secrets.smtp_user and press.secrets.smtp_password):
            new = replace(new, email_on=False)
            notes.append("The email copy is still off. It needs SMTP_USER and SMTP_PASSWORD in the .env file.")
        press.save_settings(new)
        now = press.local_time()
        if request.form.get("print"):
            press.print_issue(now)
        with ThreadPoolExecutor(MAX_FEEDS) as pool:
            problems = pool.map(lambda f: sources.feed_problem(f, now), new.feeds)
        notes += [f"{f['name']} {problem}" for f, problem in zip(new.feeds, problems) if problem]
        return settings_page(new, notes, saved=True) if notes else redirect("/")

    @app.post("/print")
    def print_now():
        if not press.settings:
            return redirect("/settings")
        press.print_issue(press.local_time())
        return redirect("/")

    return app
