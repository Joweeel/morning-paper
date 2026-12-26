"""The website: today's paper, the archive and the settings page."""
import hmac
import secrets as random
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from flask import Flask, Response, abort, g, redirect, render_template, request

from . import look, render, sources
from .config import KEEP_CHOICES, MAIL_COUNTS, MAX_FEEDS, MAX_TIMES, STOCK_SOURCES, Settings, validate
from .picture import KINDS, themed_png
from .sample import sample_edition

MIN_PASSWORD = 8
MAX_WRONG, LOCK_SECONDS = 10, 300
COOKIE, REMEMBER_SECONDS = "paper_login", 90 * 24 * 3600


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


class Remember:
    """Signs the cookie that keeps a browser signed in. A new password makes every old cookie useless."""

    def __init__(self, key_file, password, clock=time.time):
        key_file.parent.mkdir(parents=True, exist_ok=True)
        if not key_file.exists():
            key_file.touch(mode=0o600)
        if not key_file.read_bytes():
            key_file.write_bytes(random.token_bytes(32))
        self.key = hmac.digest(key_file.read_bytes(), password.encode(), "sha256")
        self.clock = clock

    def _sign(self, expires):
        return hmac.new(self.key, expires.encode(), "sha256").hexdigest()

    def cookie(self):
        expires = str(int(self.clock()) + REMEMBER_SECONDS)
        return f"{expires}.{self._sign(expires)}"

    def seconds_left(self, cookie):
        """0 if the cookie is missing, changed or too old."""
        expires, _, signature = cookie.partition(".")
        if not hmac.compare_digest(signature.encode(), self._sign(expires).encode()):
            return 0
        return max(0, int(expires) - int(self.clock()))


def create_app(press):
    if not press.secrets.password:
        raise SystemExit("Set PAPER_PASSWORD in .env first. The paper can contain private mail.")
    if len(press.secrets.password) < MIN_PASSWORD:
        raise SystemExit(f"PAPER_PASSWORD is too short. Use at least {MIN_PASSWORD} characters.")
    app, guesses = Flask(__name__), Guesses()
    remember = Remember(press.settings_file.parent / "login.key", press.secrets.password)
    app.config["MAX_CONTENT_LENGTH"] = 64_000
    token = random.token_urlsafe(32)

    @app.before_request
    def guard():
        if request.path == "/health":
            return None
        left = remember.seconds_left(request.cookies.get(COOKIE, ""))
        if not left:
            address = request.remote_addr or ""
            if guesses.blocked(address):
                return Response("Too many wrong passwords. Wait five minutes and try again.", 429, {"Retry-After": str(LOCK_SECONDS)})
            given = (request.authorization.password or "") if request.authorization else ""
            if not hmac.compare_digest(given.encode(), press.secrets.password.encode()):
                if given:  # browsers always ask once without a password
                    guesses.add(address)
                return Response("Enter any user name and the password from PAPER_PASSWORD.", 401, {"WWW-Authenticate": 'Basic realm="Morning Paper"'})
        g.renew = left < REMEMBER_SECONDS / 2  # also true right after the password was typed
        # The page token stops other websites from submitting these forms for you.
        if request.method == "POST" and not hmac.compare_digest(request.form.get("token", "").encode(), token.encode()):
            abort(400, "This page is out of date. Go back, reload it and try again.")

    @app.after_request
    def headers(response):
        response.headers["Content-Security-Policy"] = ("default-src 'none'; img-src 'self'; font-src 'self'; style-src 'unsafe-inline'; "
                                                       "form-action 'self'; frame-ancestors 'none'; base-uri 'none'")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers.setdefault("Cache-Control", "no-store")
        if g.get("renew"):
            https = request.headers.get("X-Forwarded-Proto", request.scheme) == "https"
            response.set_cookie(COOKIE, remember.cookie(), max_age=REMEMBER_SECONDS, httponly=True, samesite="Lax", secure=https)
        return response

    def page(name, status=200, **values):
        c = look.look(press.settings or Settings())
        return render_template(name, c=c, fonts=look.font_css(), token=token, ready=press.settings is not None, **values), status

    def paper(issue, settings=None):
        """Shows an issue in the saved look, or in the look being tried out if `settings` is given."""
        s = settings or press.settings or Settings()
        nav = render_template("nav.html", c=look.look(s), token=token, ready=True, preview=settings is not None)
        return render.html(issue, s, f"/picture/{s.theme}/{render.picture_kind(issue)}.png", nav, look.font_css())

    def settings_page(settings, errors=(), status=200, saved=False):
        feeds = settings.feeds + [{"name": "", "url": ""}] * (MAX_FEEDS - len(settings.feeds))
        return page("settings.html", status, s=settings, feeds=feeds, errors=errors, saved=saved, k=press.secrets, keep=KEEP_CHOICES, looks=look,
                    times=settings.times + [""] * (MAX_TIMES - len(settings.times)), counts=MAIL_COUNTS, stock_sources=STOCK_SOURCES)

    @app.get("/health")
    def health():
        return ("ok", 200) if press.healthy() else ("the clock has stopped", 503)

    @app.get("/")
    def today():
        if not press.settings:
            return redirect("/settings")
        ids = press.ids()
        return paper(press.issue(ids[0])) if ids else page("empty.html", time=render.clock(press.settings.times[0]))

    @app.get("/issue/<name>")
    def issue(name):
        found = press.issue(name)
        return paper(found) if found else abort(404)

    @app.get("/archive")
    def archive():
        issues = [press.issue(d) for d in press.ids()]
        return page("archive.html", issues=[(i, render.when(i)) for i in issues])

    @app.get("/picture/<theme>/<kind>.png")
    def picture(theme, kind):
        return Response(themed_png(kind, theme), mimetype="image/png") if kind in KINDS and theme in look.THEMES else abort(404)

    @app.get("/font/<name>.woff2")
    def font(name):
        if name not in look.FONT_FILES:
            abort(404)
        return Response((look.FONT_DIR / f"{name}.woff2").read_bytes(), mimetype="font/woff2", headers={"Cache-Control": "private, max-age=2592000"})

    @app.post("/preview")
    def preview():
        """Shows the newest issue, or a made-up one, in a look that has not been saved."""
        new, errors = validate(request.form)
        if errors:
            return settings_page(new, errors, 400)
        ids = press.ids()
        return paper({**(press.issue(ids[0]) if ids else sample_edition()), "title": new.title}, new)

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
        if new.stocks and new.stocks_from == "finnhub" and not press.secrets.finnhub_key:
            new = replace(new, stocks_from="yahoo")
            notes.append("Stock prices come from Yahoo Finance for now. Finnhub needs FINNHUB_API_KEY in the .env file.")
        press.save_settings(new)
        now = press.local_time()
        if request.form.get("print"):
            press.print_issue(now)
        with ThreadPoolExecutor(MAX_FEEDS) as pool:
            problems = pool.map(lambda f: sources.feed_problem(f, now), new.feeds)
        notes += [f"{f['name']} {problem}" for f, problem in zip(new.feeds, problems) if problem]
        if new.stocks:
            unknown = sources.stocks(new, press.secrets.finnhub_key)[1]
            if unknown:
                notes.append(f"No price was found for {', '.join(unknown)}. Check the symbol, or try another price source.")
        return settings_page(new, notes, saved=True) if notes else redirect("/")

    @app.post("/print")
    def print_now():
        if not press.settings:
            return redirect("/settings")
        press.print_issue(press.local_time())
        return redirect("/")

    return app
