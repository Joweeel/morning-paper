"""Builds one issue. Any source may fail; the paper still prints and says what is missing."""
import logging
from datetime import datetime, timedelta

import anthropic

from . import sources, writer

log = logging.getLogger(__name__)
MAX_NEWS = 6


def _same_mail(last, settings, mails, now):
    """The mail page of the last issue if nothing new has arrived since it was written, or None.

    Reusing it needs no AI. It is written again after two days, or if the settings that shape it changed.
    """
    old = (last or {}).get("briefing")
    if (not old or old["setup"] != [settings.writer, settings.mail_count] or not {m["key"] for m in mails} <= set(old["seen"])
            or now - datetime.fromisoformat(old["made"]) > timedelta(hours=sources.MAIL_HOURS)):
        return None
    return {"lead": last["lead"] if old["lead"] else None, "stories": last["mail"], "also": last["also"]}


def build(settings, secrets, now, number, volume, last=None):
    """`last` is the issue before this one. Its mail page is used again if there is no new mail."""
    missing = []

    def attempt(label, action, *args):
        try:
            return action(*args)
        except Exception as error:
            # Log only the kind of error: messages can contain private addresses.
            log.warning("%s failed: %s", label, type(error).__name__)
            missing.append(f"{label} could not be read")
            return None

    weather = attempt("Weather", sources.weather, settings) if settings.postal_code else None

    stocks = []
    if settings.stocks:
        stocks, unknown = sources.stocks(settings, secrets.finnhub_key)
        if unknown:
            missing.append(f"No stock price for {', '.join(unknown)}")

    feeds = []
    for f in settings.feeds:
        stories = attempt(f["name"], sources.feed, f, now)
        if stories == []:
            missing.append(f"{f['name']} had no stories from the last two days")
        feeds.append(stories or [])
    news = [story for row in range(max(map(len, feeds), default=0)) for f in feeds for story in f[row:row + 1]]

    events = []
    for n, url in enumerate(secrets.calendars, 1):
        events += attempt(f"Calendar {n}", sources.calendar, url, now) or []
    events.sort(key=lambda e: e["sort"])

    mails = []
    for account in secrets.inboxes:
        mails += attempt(account.label, sources.inbox, account, now, settings.skip_promos) or []
    mails = writer.without_receipts(mails)

    page = _same_mail(last, settings, mails, now)
    if page:
        briefing = last["briefing"]
        log.info("No new mail, so the last mail page is used again")
    else:
        briefing = {"made": now.isoformat(), "seen": [m["key"] for m in mails], "setup": [settings.writer, settings.mail_count]}
    if not page and mails and settings.writer != "none":
        name = "Claude" if settings.writer == "claude" else "AI"
        try:
            if settings.writer == "claude":
                page = writer.claude(mails, anthropic.Anthropic(api_key=secrets.anthropic_key, timeout=120), settings.mail_count)
            else:
                page = writer.other(mails, secrets.ai_url, secrets.ai_key, secrets.ai_model, count=settings.mail_count)
        except Exception as error:
            # A WriterError message names only the kind of failure, never any mail.
            log.warning("%s failed: %s", name, error if isinstance(error, writer.WriterError) else type(error).__name__)
            missing.append(f"{name} summaries were unavailable, so mail is shown without AI")
            briefing = None  # try the AI again next time, even with no new mail
    page = page or writer.plain(mails, settings.mail_count)
    if briefing:
        briefing = {**briefing, "lead": bool(page["lead"])}
    lead = page["lead"] or (news.pop(0) if news else None)
    news = news[:MAX_NEWS if secrets.inboxes else 2 * MAX_NEWS]

    return {"title": settings.title, "date": now.date().isoformat(), "number": number, "volume": volume,
            "inboxes": len(secrets.inboxes), "calendars": len(secrets.calendars), "weather": weather, "lead": lead, "mail": page["stories"],
            "also": page["also"], "events": events, "news": news, "stocks": stocks, "stocks_from": settings.stocks_from,
            "briefing": briefing, "same_mail_since": briefing["made"] if briefing and briefing["made"] != now.isoformat() else "",
            "missing": missing}
