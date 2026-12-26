import json
from datetime import timedelta
from email.message import EmailMessage

import pytest

from morning_paper import sources
from morning_paper.config import Inbox

from .conftest import FIXTURES


def test_weather_uses_the_readers_postal_code(settings, now):
    urls = []

    def get(url):
        urls.append(url)
        if "geocoding" in url:
            return json.dumps({"results": [{"name": "New York", "latitude": 40.7, "longitude": -74.0}]}).encode()
        return json.dumps({"daily": {"weather_code": [71], "temperature_2m_max": [40.6]}}).encode()

    w = sources.weather(settings, get)
    assert "10001" in urls[0]
    assert w == {"summary": "Snow", "kind": "snow", "high": 41}


def test_unknown_postal_code_is_an_error(settings):
    with pytest.raises(sources.SourceError):
        sources.weather(settings, lambda url: b"{}")


def test_feed_keeps_recent_safe_stories_as_plain_text(settings, now):
    stories = sources.feed(settings.feeds[0], now, lambda url: (FIXTURES / "feed.xml").read_bytes())
    assert [s["link"] for s in stories] == ["https://news.example/bridge"]
    assert stories[0]["summary"] == "Both lanes opened early Thursday."
    assert stories[0]["source"] == "Sample Gazette"


RSS = """<rss version="2.0" xmlns:media="http://search.yahoo.com/mrss/"><channel><title>x</title>%s</channel></rss>"""


def test_google_news_stories_lose_the_repeated_text(settings, now):
    item = ('<item><title>Truce holds - AP News</title><link>https://news.google.com/1</link>'
            '<description>&lt;a href="x"&gt;Truce holds&lt;/a&gt; AP News</description><source url="https://apnews.com">AP News</source></item>')
    story = sources.feed(settings.feeds[0], now, lambda url: (RSS % item).encode())[0]
    assert story["headline"] == "Truce holds" and story["summary"] == ""


def test_garbage_feed_is_an_error(settings, now):
    with pytest.raises(sources.SourceError):
        sources.feed(settings.feeds[0], now, lambda url: b"<html>login page</html>")


def test_calendar_handles_repeats_all_day_and_cancelled(now):
    events = sources.calendar("https://c.example/x.ics", now, lambda url: (FIXTURES / "calendar.ics").read_bytes())
    assert [(e["time"], e["title"], e["place"]) for e in events] == [
        ("All day", "Holiday", ""), ("9:30 AM", "Study group", "Video call")]


def make_mail(subject, body, html=False, **headers):
    m = EmailMessage()
    m["From"], m["Subject"] = "Sam <sam@example.com>", subject
    for k, v in headers.items():
        m[k.replace("_", "-")] = v
    m.set_content(body, subtype="html" if html else "plain")
    return m.as_bytes()


class FakeImap:
    def __init__(self, messages):
        self.messages, self.calls = messages, []

    def login(self, *a): self.calls.append("login")
    def select(self, box, readonly=False): self.calls.append(("select", readonly)); return "OK", [b"1"]
    def search(self, charset, *criteria): self.calls.append(criteria); return "OK", [b" ".join(str(i + 1).encode() for i in range(len(self.messages)))]
    def fetch(self, num, parts):
        self.calls.append(parts)
        when, raw = self.messages[int(num) - 1]
        stamp = when.strftime("%d-") + "Dec" + when.strftime("-%Y %H:%M:%S %z")
        return "OK", [(f'{int(num)} (X-GM-THRID 1852000000000000000 INTERNALDATE "{stamp}" BODY[]<0> {{{len(raw)}}}'.encode(), raw), b")"]
    def logout(self): self.calls.append("logout")


def test_inbox_is_read_only_recent_and_clean(now):
    imap = FakeImap([
        (now - timedelta(hours=2), make_mail("Hi", "<p>Hello <a href='https://x.example'>link</a></p>", html=True)),
        (now - timedelta(hours=50), make_mail("Too old", "x")),
        (now - timedelta(hours=1), make_mail("Sale", "Buy", List_Unsubscribe="<https://x.example>")),
    ])
    mails = sources.inbox(Inbox("Personal inbox", "h", "u", "p"), now, connect=lambda host: imap)
    assert [m["subject"] for m in mails] == ["Sale", "Hi"]
    assert mails[0]["bulk"] and not mails[1]["bulk"]
    assert mails[1]["body"] == "Hello link" and mails[1]["domain"] == "example.com"
    assert ("select", True) in imap.calls and "logout" in imap.calls
    assert all("BODY.PEEK" in c for c in imap.calls if isinstance(c, str) and "BODY" in c)


def test_one_unreadable_mail_does_not_stop_the_rest(now):
    broken = b"From: a@example.com\r\nSubject: Odd\r\nContent-Type: text/plain; charset=nope-8\r\n\r\nhi"
    imap = FakeImap([(now, broken), (now, make_mail("Fine", "ok"))])
    assert "Fine" in [m["subject"] for m in sources.inbox(Inbox("I", "h", "u", "p"), now, connect=lambda h: imap)]


def test_get_refuses_local_files():
    with pytest.raises(sources.SourceError):
        sources.http_get("file:///etc/passwd")


def test_feed_problems_are_explained(settings, now):
    source, good = settings.feeds[0], (FIXTURES / "feed.xml").read_bytes()
    def refused(url): raise OSError("401")
    assert sources.feed_problem(source, now, lambda url: good) is None
    assert "not a news feed" in sources.feed_problem(source, now, lambda url: b"<html></html>")
    assert "no stories" in sources.feed_problem(source, now + timedelta(days=30), lambda url: good)
    assert "could not be opened" in sources.feed_problem(source, now, refused)


def test_gmail_skips_promotions_and_links_to_the_message(now):
    imap = FakeImap([(now, make_mail("Hi", "x"))])
    account = Inbox("P", "imap.gmail.com", "a+b@gmail.com", "p")
    mail = sources.inbox(account, now, connect=lambda h: imap)[0]
    assert mail["link"] == "https://mail.google.com/mail/u/?authuser=a%2Bb%40gmail.com#all/" + format(1852000000000000000, "x")
    assert any("-category:promotions" in str(c) for c in imap.calls)
    sources.inbox(account, now, skip_promos=False, connect=lambda h: imap)
    assert "-category:promotions" not in str(imap.calls[-3:])


def test_other_mail_servers_get_no_link(now):
    imap = FakeImap([(now, make_mail("Hi", "x"))])
    assert sources.inbox(Inbox("P", "imap.other.example", "u", "p"), now, connect=lambda h: imap)[0]["link"] == ""


def test_stock_prices_from_each_source(settings):
    from dataclasses import replace
    asked = []

    def get(url, headers=None):
        asked.append((url, headers))
        if "NOPE" in url:
            raise OSError("404")
        if "yahoo" in url:
            return b'{"chart": {"result": [{"meta": {"regularMarketPrice": 1210, "chartPreviousClose": 1100}}]}}'
        if "cnbc" in url:
            return b'{"FormattedQuoteResult": {"FormattedQuote": [{"last": "1,210.00", "change_pct": "+10.00%"}]}}'
        return b'{"c": 1210, "dp": 10}'

    for name in ("yahoo", "cnbc", "finnhub"):
        quotes, unknown = sources.stocks(replace(settings, stocks=["^GSPC", "NOPE"], stocks_from=name), "secret", get)
        assert (quotes[0]["symbol"], quotes[0]["price"], quotes[0]["change"]) == ("^GSPC", "1,210.00", 10.0) and unknown == ["NOPE"]
    assert not any("secret" in url for url, _ in asked) and asked[-1][1] == {"X-Finnhub-Token": "secret"}


def test_each_message_keeps_the_same_key(now):
    first, second = make_mail("Hi", "x", Message_ID="<1@x.example>"), make_mail("Hi", "x", Message_ID="<2@x.example>")
    read = lambda *m: [x["key"] for x in sources.inbox(Inbox("I", "h", "u", "p"), now, connect=lambda h: FakeImap([(now, r) for r in m]))]
    assert read(first) == read(first) and len(set(read(first, second))) == 2
