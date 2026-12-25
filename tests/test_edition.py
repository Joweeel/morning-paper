import json
from dataclasses import replace

from morning_paper import edition, render, sources, writer
from morning_paper.config import Inbox, Secrets, Settings
from morning_paper.picture import KINDS, themed_png
from morning_paper.sample import sample_edition

SECRETS = Secrets(password="pw", inboxes=[Inbox("Personal inbox", "h", "u", "p")], calendars=["https://c.example/secret.ics"])


def stub(monkeypatch, mails):
    monkeypatch.setattr(sources, "weather", lambda s: {"summary": "Snow", "kind": "snow", "high": 41})
    monkeypatch.setattr(sources, "feed", lambda f, now: [{"headline": "Bridge", "summary": "Open.", "source": f["name"], "link": "https://news.example/1"}])
    monkeypatch.setattr(sources, "calendar", lambda u, now: [{"time": "9:30 AM", "title": "Study", "place": "", "sort": "1"}])
    monkeypatch.setattr(sources, "inbox", lambda i, now, skip: mails)


def fail(*a, **k):
    raise RuntimeError("secret.ics hunter2")


def test_full_edition(monkeypatch, settings, now, mails):
    stub(monkeypatch, mails)
    e = edition.build(settings, SECRETS, now, number=1, volume=1)
    assert e["date"] == "2026-12-25" and e["lead"]["headline"].startswith("Action required")
    assert e["news"] and e["events"] and e["weather"]["high"] == 41 and e["missing"] == []
    json.dumps(e)


def test_paper_still_prints_when_everything_fails(monkeypatch, settings, now):
    for name in ("weather", "feed", "calendar", "inbox"):
        monkeypatch.setattr(sources, name, fail)
    e = edition.build(settings, SECRETS, now, number=1, volume=1)
    assert len(e["missing"]) == 4 and e["lead"] is None
    page = render.html(e, Settings(), "x.png") + render.text(e)
    assert "Missing today" in page and "Personal inbox" in page
    assert "hunter2" not in page and "secret.ics" not in page


def test_claude_failure_falls_back_and_says_so(monkeypatch, settings, now, mails):
    stub(monkeypatch, mails)
    def broken(*a): raise writer.WriterError("down")
    monkeypatch.setattr(writer, "claude", broken)
    e = edition.build(replace(settings, writer="claude"), replace(SECRETS, anthropic_key="k"), now, number=1, volume=1)
    assert e["lead"]["headline"].startswith("Action required")
    assert any("Claude" in m for m in e["missing"])


def test_no_ai_never_calls_claude(monkeypatch, settings, now, mails):
    stub(monkeypatch, mails)
    monkeypatch.setattr(writer, "claude", fail)
    assert edition.build(settings, replace(SECRETS, anthropic_key="k"), now, number=1, volume=1)["missing"] == []


def test_receipts_never_reach_the_paper(monkeypatch, settings, now, mails):
    subjects = ["Your SimpleFIN Bridge receipt", "Your Pro subscription is confirmed", "Order #12 confirmed", "Thanks for your purchase"]
    stub(monkeypatch, [{**mails[1], "sender": "Till", "subject": s} for s in subjects] + mails)
    e = edition.build(settings, SECRETS, now, number=1, volume=1)
    assert "Till" not in json.dumps(e) and "Lunch?" in json.dumps(e)
    kept = ["Payment failed: order not confirmed", "Re: receipt for the trip", "Interview confirmed"]
    assert len(writer.without_receipts([{"subject": s} for s in kept])) == 3


def test_news_leads_when_there_is_no_mail(monkeypatch, settings, now):
    stub(monkeypatch, [])
    e = edition.build(settings, SECRETS, now, number=1, volume=1)
    assert e["lead"]["headline"] == "Bridge" and e["news"] == []


def test_sample_renders_in_both_themes():
    e = sample_edition()
    light, dark = render.html(e, Settings(), "p.png"), render.html(e, Settings(theme="dark"), "p.png")
    assert light != dark
    for part in ("The Mail", "The Day Ahead", "The News", "The Weather", "Clear, 41°", "Vol. I, No. 1", "Friday, December 25, 2026"):
        assert part in light and part in dark
    assert "PACKAGE HELD" in render.text(e)
    assert len(light.encode()) < 100_000  # Gmail clips messages over about 102 KB


def test_the_paper_fills_the_window():
    assert "max-width:860px" not in render.html(sample_edition(), Settings(), "p.png")


def test_everything_from_outside_is_escaped():
    e, bad = sample_edition(), '<img src=x onerror="alert(1)">'
    e["title"] = bad
    e["also"] = bad
    e["weather"].update(summary=bad)
    e["missing"] = [bad]
    for s in [e["lead"], *e["mail"], *e["news"]]:
        s.update(headline=bad, summary=bad, source=bad, deck=bad)
    for s in e["news"]:
        s["link"] = "javascript:alert(1)"
    for x in e["events"]:
        x.update(time=bad, title=bad, place=bad)
    page = render.html(e, Settings(), "p.png").lower()
    assert "<img src=x" not in page and "javascript:" not in page


def test_every_weather_has_a_picture():
    for kind in KINDS:
        assert themed_png(kind, "light").startswith(b"\x89PNG")
    assert themed_png("clear", "light") != themed_png("clear", "midnight")


def test_news_fills_the_page_when_no_mail_or_calendar_is_connected(monkeypatch, settings, now):
    stub(monkeypatch, [])
    monkeypatch.setattr(sources, "feed", lambda f, now: [{"headline": f"Story {n}", "summary": "", "source": "G", "link": "https://news.example/1"} for n in range(5)])
    page = render.html(edition.build(settings, Secrets(password="pw"), now, number=1, volume=1), Settings(), "p.png")
    assert "The Mail" not in page and "The Day Ahead" not in page and "0 inboxes" not in page
    assert "More News" in page and all(f"Story {n}" in page for n in range(1, 5))


def test_a_feed_that_stopped_updating_is_reported(monkeypatch, settings, now, mails):
    stub(monkeypatch, mails)
    monkeypatch.setattr(sources, "feed", lambda f, now: [])
    assert edition.build(settings, SECRETS, now, number=1, volume=1)["missing"] == ["Sample Gazette had no stories from the last two days"]


def test_other_ai_failure_falls_back_and_says_so(monkeypatch, settings, now, mails):
    stub(monkeypatch, mails)
    monkeypatch.setattr(writer, "other", fail)
    e = edition.build(replace(settings, writer="other"), replace(SECRETS, ai_key="k"), now, number=1, volume=1)
    assert e["lead"]["headline"].startswith("Action required") and "without AI" in e["missing"][0]
