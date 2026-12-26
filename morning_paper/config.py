"""Settings come from the settings page. Secrets come only from environment variables."""
import json
import re
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from .look import ACCENTS, FONTS, NAMEPLATES, SIZES, THEMES, is_color

MAX_FEEDS = 5
MAX_TIMES = 6
MAX_STOCKS = 12
MAIL_COUNTS = (5, 10, 15, 20, 30)
STOCK_SOURCES = {"yahoo": "Yahoo Finance", "cnbc": "CNBC", "finnhub": "Finnhub (needs a free key)"}
KEEP_CHOICES = {"0": "Forever", "30": "30 days", "90": "90 days", "365": "1 year"}
# People paste a paper's home page, so these are swapped for its feed. AP has no public feed, so Google News lists its stories.
HOME_PAGES = {
    "apnews.com": "https://news.google.com/rss/search?q=site:apnews.com+when:1d&hl=en-US&gl=US&ceid=US:en",
    "theguardian.com": "https://www.theguardian.com/us-news/rss",
    "wsj.com": "https://feeds.content.dowjones.io/public/rss/RSSWorldNews",
}


@dataclass(frozen=True)
class Settings:
    title: str = "The Morning Paper"
    theme: str = "light"
    writer: str = "none"
    skip_promos: bool = True
    country: str = "US"
    postal_code: str = ""
    units: str = "fahrenheit"
    times: list = field(default_factory=lambda: ["08:30", "14:00", "21:00"])
    timezone: str = "America/New_York"
    email_on: bool = False
    email_to: str = ""
    feeds: list = field(default_factory=list)
    keep_days: int = 0  # 0 keeps every issue
    font: str = "broadsheet"
    nameplate: str = "match"
    accent: str = next(iter(ACCENTS))
    text_size: str = "normal"
    caps: bool = True
    mail_count: int = 10  # messages shown, counting the top headline
    stocks_from: str = "yahoo"
    stocks: list = field(default_factory=list)


@dataclass(frozen=True)
class Inbox:
    label: str
    host: str
    user: str
    password: str = field(repr=False)


@dataclass(frozen=True)
class Secrets:
    password: str = field(default="", repr=False)
    inboxes: list = field(default_factory=list)
    calendars: list = field(default_factory=list, repr=False)
    anthropic_key: str = field(default="", repr=False)
    ai_url: str = ""
    ai_key: str = field(default="", repr=False)
    ai_model: str = ""
    ai_ready: bool = False
    finnhub_key: str = field(default="", repr=False)
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = field(default="", repr=False)

    @property
    def ai_host(self):
        return urlsplit(self.ai_url).hostname or ""

    @classmethod
    def from_env(cls, env):
        inboxes, calendars = [], []
        for n in range(1, 6):
            user, password = env.get(f"INBOX_{n}_USER"), env.get(f"INBOX_{n}_PASSWORD")
            if user and password:
                inboxes.append(Inbox(env.get(f"INBOX_{n}_LABEL") or f"Inbox {n}",
                                     env.get(f"INBOX_{n}_HOST") or "imap.gmail.com", user, password))
            if env.get(f"CALENDAR_{n}_URL"):
                calendars.append(env[f"CALENDAR_{n}_URL"])
        smtp_host = env.get("SMTP_HOST") or "smtp.gmail.com"
        smtp_user, smtp_password = env.get("SMTP_USER", ""), env.get("SMTP_PASSWORD", "")
        if not smtp_user and smtp_host == "smtp.gmail.com" and inboxes and inboxes[0].host == "imap.gmail.com":
            smtp_user, smtp_password = inboxes[0].user, inboxes[0].password  # one Gmail app password does both jobs
        return cls(password=env.get("PAPER_PASSWORD", ""), inboxes=inboxes, calendars=calendars,
                   anthropic_key=env.get("ANTHROPIC_API_KEY", ""),
                   ai_url=(env.get("AI_BASE_URL") or "https://api.groq.com/openai/v1").rstrip("/"),
                   ai_key=env.get("AI_API_KEY", ""), ai_model=env.get("AI_MODEL") or "openai/gpt-oss-120b",
                   ai_ready=bool(env.get("AI_API_KEY") or env.get("AI_BASE_URL")),
                   finnhub_key=env.get("FINNHUB_API_KEY", ""), smtp_host=smtp_host, smtp_port=int(env.get("SMTP_PORT") or 587),
                   smtp_user=smtp_user, smtp_password=smtp_password)


def load(path):
    path = Path(path)
    if not path.exists():
        return None
    # Ignore settings this version does not know, so moving between versions never stops the app.
    data = json.loads(path.read_text(encoding="utf-8"))
    if "time" in data:  # versions with one issue a day
        data.setdefault("times", [data["time"]])
    known = {f.name for f in fields(Settings)}
    return Settings(**{k: v for k, v in data.items() if k in known})


def save(path, settings):
    write_json(path, asdict(settings))


def write_json(path, data):
    """Writes to a temporary file first, so a crash cannot leave half a file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    temp.replace(path)


def is_web_url(url):
    try:
        parts = urlsplit(url)
        return parts.scheme in ("http", "https") and bool(parts.hostname)
    except ValueError:
        return False


def feed_address(url):
    """Swaps a known paper's home page for its feed. Any other address is kept."""
    if not is_web_url(url):
        return url
    parts = urlsplit(url)
    home = parts.path in ("", "/") and not parts.query
    return HOME_PAGES.get(parts.hostname.removeprefix("www."), url) if home else url


def validate(form):
    """Checks the settings form. Returns the settings and a list of problems."""
    get = lambda key: str(form.get(key, "")).strip()
    errors = []

    def check(ok, message):
        if not ok:
            errors.append(message)

    feeds = []
    for n in range(1, MAX_FEEDS + 1):
        url = feed_address(get(f"feed_url_{n}"))
        if url:
            check(is_web_url(url), f"News source {n} needs a web address that starts with https:// or http://.")
            feeds.append({"name": get(f"feed_name_{n}")[:60] or f"Source {n}", "url": url})
    times = sorted({get(f"time_{n}") for n in range(1, MAX_TIMES + 1)} - {""})
    stocks = list(dict.fromkeys(re.split(r"[\s,;]+", get("stocks").upper().strip(" ,;")))) if get("stocks") else []
    s = Settings(title=get("title"), theme=get("theme"), writer=get("writer"),
                 skip_promos=bool(get("skip_promos")), country=get("country").upper(),
                 postal_code=get("postal_code"), units=get("units"), times=times, timezone=get("timezone"),
                 email_on=bool(get("email_on")), email_to=get("email_to"), feeds=feeds,
                 keep_days=int(get("keep_days")) if get("keep_days") in KEEP_CHOICES else 0,
                 font=get("font") or Settings.font, nameplate=get("nameplate") or Settings.nameplate,
                 accent=get("accent").lower() or Settings.accent, text_size=get("text_size") or Settings.text_size,
                 caps=bool(get("caps")), stocks=stocks, stocks_from=get("stocks_from") or Settings.stocks_from,
                 mail_count=int(get("mail_count")) if get("mail_count") in map(str, MAIL_COUNTS) else Settings.mail_count)
    check(0 < len(s.title) <= 40, "The paper needs a name of 1 to 40 characters.")
    check(s.theme in THEMES, "Pick one of the paper colors.")
    check(s.font in FONTS, "Pick one of the font styles.")
    check(s.nameplate in NAMEPLATES, "Pick one of the nameplate styles.")
    check(is_color(s.accent), "The accent color must look like #9b2226.")
    check(s.text_size in SIZES, "Pick a text size.")
    check(s.writer in ("none", "claude", "other"), "Pick who writes the mail summaries.")
    check(re.fullmatch(r"[A-Z]{2}", s.country), "The country must be a two-letter code, such as US.")
    check(re.fullmatch(r"[A-Za-z0-9 -]{0,12}", s.postal_code), "The ZIP or postal code can only use letters, numbers, spaces and dashes.")
    check(s.units in ("fahrenheit", "celsius"), "Pick Fahrenheit or Celsius.")
    check(s.times, "Pick at least one time to print.")
    for t in s.times:
        check(re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t), f"The time {t} is not valid. Use 24-hour time, such as 08:30.")
    check(s.stocks_from in STOCK_SOURCES, "Pick where stock prices come from.")
    check(len(s.stocks) <= MAX_STOCKS, f"Follow up to {MAX_STOCKS} stocks.")
    for symbol in s.stocks:
        check(re.fullmatch(r"[A-Z0-9.^=-]{1,12}", symbol), f"{symbol[:20]} is not a stock symbol. Use symbols such as AAPL, not company names.")
    try:
        ZoneInfo(s.timezone)
    except Exception:
        errors.append("The time zone is not valid. Use a name such as America/New_York.")
    if s.email_on or s.email_to:
        check(re.fullmatch(r"[^\s@,;<>]+@[^\s@,;<>]+\.[^\s@,;<>]+", s.email_to), "The delivery email address is not valid.")
    return s, errors
