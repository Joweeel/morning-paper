"""Collects the raw material: weather, feeds, calendars and mail. Nothing here writes to any of them."""
import calendar as cal
import email
import email.policy
import hashlib
import imaplib
import json
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, time, timedelta, timezone
from email.utils import parseaddr
from urllib.parse import quote, urlencode

import feedparser
import icalendar
import recurring_ical_events

from .config import is_web_url
from .text import clean, clip, html_to_text

TIMEOUT = 20
MAX_BYTES = 5_000_000
MAX_MAILS = 40
MAIL_HOURS = 48
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


class SourceError(Exception):
    pass


def http_get(url, headers=None):
    if not is_web_url(url):
        raise SourceError("not a web address")
    request = urllib.request.Request(url, headers={"User-Agent": "morning-paper/0.1", **(headers or {})})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise SourceError("the file is too large")
    return data


def _sky(code):
    """Maps Open-Meteo's WMO weather codes to words and a picture."""
    if code <= 1: return "Clear", "clear"
    if code == 2: return "Partly cloudy", "clear"
    if code == 3: return "Cloudy", "cloud"
    if code <= 48: return "Fog", "cloud"
    if code <= 57: return "Drizzle", "rain"
    if code <= 67: return "Rain", "rain"
    if code <= 77 or code in (85, 86): return "Snow", "snow"
    if code <= 82: return "Showers", "rain"
    return "Thunderstorms", "rain"


def weather(settings, get=http_get):
    places = json.loads(get("https://geocoding-api.open-meteo.com/v1/search?" + urlencode(
        {"name": settings.postal_code, "countryCode": settings.country, "count": 1}))).get("results")
    if not places:
        raise SourceError("postal code not found")
    place = places[0]
    day = json.loads(get("https://api.open-meteo.com/v1/forecast?" + urlencode({
        "latitude": place["latitude"], "longitude": place["longitude"], "temperature_unit": settings.units,
        "timezone": settings.timezone, "forecast_days": 1,
        "daily": "weather_code,temperature_2m_max"})))["daily"]
    summary, kind = _sky(day["weather_code"][0])
    return {"summary": summary, "kind": kind, "high": round(day["temperature_2m_max"][0])}


def _quote(symbol, price, change, link=""):
    return {"symbol": symbol, "price": f"{float(price):,.2f}", "change": round(float(change), 2), "link": link}


def _yahoo(symbol, get):
    meta = json.loads(get(f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(symbol, safe='')}?range=1d&interval=1d"))["chart"]["result"][0]["meta"]
    price, before = meta["regularMarketPrice"], meta.get("chartPreviousClose")
    change = meta.get("regularMarketChangePercent")
    if change is None:
        change = (price / before - 1) * 100
    return _quote(symbol, price, change, f"https://finance.yahoo.com/quote/{quote(symbol, safe='')}")


def _cnbc(symbol, get):
    q = json.loads(get("https://quote.cnbc.com/quote-html-webservice/restQuote/symbolType/symbol?" + urlencode(
        {"symbols": symbol, "requestMethod": "itv", "noform": 1, "partnerId": 2, "output": "json"})))["FormattedQuoteResult"]["FormattedQuote"][0]
    change = q["change_pct"].replace("UNCH", "0").strip("%+").replace(",", "")
    return _quote(symbol, re.sub(r"[^\d.]", "", q["last"]), change, f"https://www.cnbc.com/quotes/{quote(symbol, safe='')}")


def _finnhub(symbol, get, key):
    q = json.loads(get("https://finnhub.io/api/v1/quote?" + urlencode({"symbol": symbol}), {"X-Finnhub-Token": key}))
    if not q.get("c"):
        raise SourceError("unknown symbol")
    return _quote(symbol, q["c"], q["dp"])


def stocks(settings, key="", get=http_get):
    """Returns the quotes and the symbols that gave none."""
    def one(symbol):
        try:
            if settings.stocks_from == "finnhub":
                return _finnhub(symbol, get, key)
            return (_cnbc if settings.stocks_from == "cnbc" else _yahoo)(symbol, get)
        except Exception:
            return None

    with ThreadPoolExecutor(4) as pool:
        quotes = list(pool.map(one, settings.stocks))
    return [q for q in quotes if q], [s for s, q in zip(settings.stocks, quotes) if not q]


def feed(source, now, get=http_get, limit=5):
    """The first recent stories, in the order the publisher put them."""
    parsed = feedparser.parse(get(source["url"]))
    if not parsed.version:
        raise SourceError("not a news feed")
    stories = []
    for entry in parsed.entries:
        stamp = entry.get("published_parsed") or entry.get("updated_parsed")
        when = datetime.fromtimestamp(cal.timegm(stamp), timezone.utc) if stamp else None
        headline = html_to_text(entry.get("title", ""))
        if (when and now - when > timedelta(hours=48)) or not headline or not is_web_url(entry.get("link", "")):
            continue
        # Google News adds the publisher to each headline and repeats the headline as the summary.
        publisher = (entry.get("source") or {}).get("title")
        if publisher:
            headline = headline.removesuffix(f" - {publisher}")
        summary = html_to_text(entry.get("summary", ""))
        stories.append({"headline": clip(headline, 120), "summary": "" if summary.startswith(headline) else clip(summary, 170),
                        "source": source["name"], "link": entry["link"]})
        if len(stories) == limit:
            break
    return stories


def feed_problem(source, now, get=http_get):
    """Says in plain words why a feed gives no stories, or returns None if it works."""
    try:
        return None if feed(source, now, get) else "has no stories from the last two days. The feed may have moved or closed."
    except SourceError:
        return "is not a news feed. Look for the site's RSS address, not its home page."
    except Exception:
        return "could not be opened. The address may be wrong, or the site may block apps."


def clock(moment):
    return f"{moment.hour % 12 or 12}:{moment:%M} {'AM' if moment.hour < 12 else 'PM'}"


def calendar(url, now, get=http_get):
    book = icalendar.Calendar.from_ical(get(url))
    start = datetime.combine(now.date(), time.min, now.tzinfo)
    events = []
    for event in recurring_ical_events.of(book).between(start, start + timedelta(days=1)):
        if str(event.get("STATUS", "")).upper() == "CANCELLED":
            continue
        begins = event["DTSTART"].dt
        if isinstance(begins, datetime):
            begins = begins.replace(tzinfo=now.tzinfo) if begins.tzinfo is None else begins.astimezone(now.tzinfo)
            label, sort = ("Ongoing", "0") if begins < start else (clock(begins), begins.strftime("%H:%M"))
        else:
            label, sort = "All day", ""
        events.append({"time": label, "sort": sort, "title": clip(str(event.get("SUMMARY", "Untitled event")), 80),
                       "place": clip(clean(str(event.get("LOCATION", ""))), 40)})
    return sorted(events, key=lambda e: e["sort"])


def _body(message):
    part = message.get_body(("plain", "html"))
    if part is None:
        return ""
    try:
        content = part.get_content()
    except (LookupError, ValueError, KeyError):
        content = (part.get_payload(decode=True) or b"").decode("utf-8", "replace")
    return html_to_text(content) if part.get_content_type() == "text/html" else content


def inbox(account, now, skip_promos=True, connect=lambda host: imaplib.IMAP4_SSL(host, timeout=TIMEOUT)):
    """Reads unread mail from the last two days. Opens the box read-only, and PEEK leaves mail unread."""
    gmail = account.host == "imap.gmail.com"  # Gmail adds its own search words and message links
    imap = connect(account.host)
    try:
        imap.login(account.user, account.password)
        imap.select("INBOX", readonly=True)
        since = (now - timedelta(hours=MAIL_HOURS)).date()
        if gmail:
            junk = " -category:promotions -category:social" if skip_promos else ""
            _, found = imap.search(None, "X-GM-RAW", f'"is:unread newer_than:3d{junk}"')
        else:
            _, found = imap.search(None, "UNSEEN", "SINCE", f"{since.day:02d}-{MONTHS[since.month - 1]}-{since.year}")
        mails = []
        for number in reversed(found[0].split()[-MAX_MAILS:]):
            _, parts = imap.fetch(number.decode(), f"({'X-GM-THRID ' if gmail else ''}INTERNALDATE BODY.PEEK[]<0.65536>)")
            raw = next((p[1] for p in parts if isinstance(p, tuple)), None)
            around = b" ".join(p[0] if isinstance(p, tuple) else p for p in parts if p)
            stamp = re.search(rb'INTERNALDATE "([^"]+)"', around)
            thread = re.search(rb"X-GM-THRID (\d+)", around) if gmail else None
            link = f"https://mail.google.com/mail/u/?authuser={quote(account.user, safe='')}#all/{int(thread[1]):x}" if thread else ""
            if raw is None:
                continue
            if stamp:
                arrived = datetime.strptime(stamp[1].decode().strip(), "%d-%b-%Y %H:%M:%S %z")
                if now - arrived > timedelta(hours=MAIL_HOURS):
                    continue
            try:
                message = email.message_from_bytes(raw, policy=email.policy.default)
                name, address = parseaddr(str(message.get("From", "")))
                sent_id = str(message.get("Message-ID") or (stamp and stamp[1]) or "") + address + str(message.get("Subject", ""))
                mails.append({"key": hashlib.sha256(sent_id.encode("utf-8", "replace")).hexdigest()[:16], "inbox": account.label, "link": link, "sender": clip(name or address or "Unknown sender", 50),
                              "domain": clip(address.rpartition("@")[2], 60),
                              "subject": clip(clean(str(message.get("Subject", ""))), 150) or "(no subject)",
                              "body": clip(clean(_body(message)), 1500),
                              "bulk": bool(message.get("List-Unsubscribe") or message.get("List-Id"))})
            except Exception:  # one malformed message must not lose the others
                continue
        return mails
    finally:
        try:
            imap.logout()
        except Exception:
            pass
