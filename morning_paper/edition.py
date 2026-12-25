"""Builds one issue. Any source may fail; the paper still prints and says what is missing."""
import logging

import anthropic

from . import sources, writer

log = logging.getLogger(__name__)
MAX_NEWS = 6


def build(settings, secrets, now, number, volume):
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

    page = None
    if mails and settings.writer != "none":
        name = "Claude" if settings.writer == "claude" else "AI"
        try:
            if settings.writer == "claude":
                page = writer.claude(mails, anthropic.Anthropic(api_key=secrets.anthropic_key, timeout=120))
            else:
                page = writer.other(mails, secrets.ai_url, secrets.ai_key, secrets.ai_model)
        except Exception as error:
            # A WriterError message names only the kind of failure, never any mail.
            log.warning("%s failed: %s", name, error if isinstance(error, writer.WriterError) else type(error).__name__)
            missing.append(f"{name} summaries were unavailable, so mail is shown without AI")
    page = page or writer.plain(mails)
    lead = page["lead"] or (news.pop(0) if news else None)
    news = news[:MAX_NEWS if secrets.inboxes else 2 * MAX_NEWS]

    return {"title": settings.title, "date": now.date().isoformat(), "number": number, "volume": volume,
            "inboxes": len(secrets.inboxes), "calendars": len(secrets.calendars), "weather": weather, "lead": lead, "mail": page["stories"],
            "also": page["also"], "events": events, "news": news, "missing": missing}
