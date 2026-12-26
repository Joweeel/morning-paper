import base64
from dataclasses import replace
from datetime import timedelta

import pytest

from morning_paper import mailer, press, sources
from morning_paper.config import Secrets, Settings
from morning_paper.look import FONT_FILES
from morning_paper.press import Press
from morning_paper.sample import sample_edition
from morning_paper.web import MAX_WRONG, REMEMBER_SECONDS, Guesses, Remember, create_app

from .test_text_config import FORM

AUTH = {"Authorization": "Basic " + base64.b64encode(b"reader:long-enough").decode()}


@pytest.fixture
def paper(tmp_path, monkeypatch, now):
    def build(settings, secrets, when, number, volume, last=None):
        return {**sample_edition(), "date": when.date().isoformat(), "number": number, "volume": volume}
    monkeypatch.setattr(press.edition, "build", build)
    monkeypatch.setattr(sources, "feed_problem", lambda source, when: None)
    return Press(tmp_path, Secrets(password="long-enough"))


@pytest.fixture
def client(paper):
    return create_app(paper).test_client()


def token(client):
    page = client.get("/settings", headers=AUTH).text
    return page.split('name="token" value="')[1].split('"')[0]


def test_password_is_required_everywhere(client):
    for path in ("/", "/settings", "/archive", "/issue/2026-12-25", "/picture/light/clear.png", "/font/playfair.woff2"):
        assert client.get(path).status_code == 401
    assert client.get("/health").status_code == 200


def test_app_refuses_to_start_without_a_password(tmp_path):
    with pytest.raises(SystemExit):
        create_app(Press(tmp_path, Secrets(password="")))


def test_first_visit_goes_to_settings(client):
    assert client.get("/", headers=AUTH).location == "/settings"


def test_save_print_read_and_switch_theme(client):
    t = token(client)
    assert client.post("/settings", headers=AUTH, data={**FORM, "token": t}).status_code == 302
    assert client.post("/print", headers=AUTH, data={"token": t}).status_code == 302
    page = client.get("/", headers=AUTH)
    assert "PACKAGE HELD" in page.text and "#1f1f1e" in page.text
    client.post("/settings", headers=AUTH, data={**FORM, "theme": "light", "token": t})
    assert "#1f1f1e" not in client.get("/", headers=AUTH).text
    assert "default-src 'none'" in page.headers["Content-Security-Policy"]


def test_posts_need_the_page_token(client):
    assert client.post("/settings", headers=AUTH, data=FORM).status_code == 400
    assert client.post("/print", headers=AUTH).status_code == 400


def test_bad_settings_show_a_message_and_keep_input(client):
    r = client.post("/settings", headers=AUTH, data={**FORM, "time_1": "99:99", "title": "<b>x", "token": token(client)})
    assert r.status_code == 400 and "99:99" in r.text and "<b>x" not in r.text


@pytest.mark.parametrize("extra,name", [({"writer": "claude"}, "ANTHROPIC_API_KEY"), ({"writer": "other"}, "AI_API_KEY"),
                                        ({"email_on": "on", "email_to": "a@example.com"}, "SMTP_USER")])
def test_option_without_its_key_is_explained_and_the_rest_is_saved(client, paper, extra, name):
    r = client.post("/settings", headers=AUTH, data={**FORM, **extra, "token": token(client)})
    assert r.status_code == 200 and name in r.text and "Settings saved" in r.text
    saved = paper.settings
    assert len(saved.feeds) == 1 and saved.writer == "none" and not saved.email_on


def test_feed_problem_is_shown_when_saving(client, paper, monkeypatch):
    monkeypatch.setattr(sources, "feed_problem", lambda source, when: "is not a feed")
    r = client.post("/settings", headers=AUTH, data={**FORM, "token": token(client)})
    assert "Gazette is not a feed" in r.text and paper.settings.feeds


def test_issue_dates_cannot_be_paths(client):
    for bad in ("..%2f..%2fsettings", "nope", "2026-13-40", "2026-12-24", "2026-12-25-9", "2026-12-25-0800x"):
        assert client.get(f"/issue/{bad}", headers=AUTH).status_code == 404


def test_prints_once_after_the_printing_time(paper, settings, now):
    assert not paper.tick(now)  # not set up yet
    paper.save_settings(settings)
    assert not paper.tick(now - timedelta(minutes=1))
    assert paper.tick(now)
    assert not paper.tick(now + timedelta(hours=3))
    assert paper.tick(now + timedelta(days=1))
    assert [paper.issue(d)["number"] for d in paper.ids()] == [2, 1]


def test_reprinting_keeps_the_issue_number(paper, settings, now):
    paper.save_settings(settings)
    paper.print_issue(now)
    assert paper.print_issue(now)["number"] == 1


def test_email_failure_keeps_the_issue(paper, settings, now, monkeypatch):
    paper.save_settings(replace(settings, email_on=True, email_to="a@example.com"))
    def down(*a): raise OSError("password in here")
    monkeypatch.setattr(mailer, "send", down)
    assert paper.tick(now)
    issue = paper.issue("2026-12-25-0800")
    assert any("email" in m.lower() for m in issue["missing"]) and "password" not in str(issue["missing"])


def test_email_has_text_html_and_picture():
    m = mailer.message(sample_edition(), Settings(), "from@example.com", "to@example.com", b"\x89PNG")
    types = [p.get_content_type() for p in m.walk()]
    assert "text/plain" in types and "text/html" in types and "image/png" in types
    assert "cid:picture" in m.get_body(("html",)).get_content()


def test_save_and_print_makes_a_new_issue(client, paper):
    r = client.post("/settings", headers=AUTH, data={**FORM, "skip_promos": "on", "print": "1", "token": token(client)})
    assert r.status_code == 302 and paper.ids() and paper.settings.skip_promos


def test_mail_stories_have_an_open_email_link(client):
    from morning_paper import render
    e = sample_edition()
    e["lead"]["link"] = "https://mail.google.com/mail/u/?authuser=me#all/1"
    assert "Open email" in render.html(e, Settings(), "p.png")


def test_short_passwords_are_refused(tmp_path):
    with pytest.raises(SystemExit):
        create_app(Press(tmp_path, Secrets(password="short")))


def test_guessing_the_password_is_stopped(client):
    wrong = {"Authorization": "Basic " + base64.b64encode(b"reader:guess").decode()}
    for _ in range(MAX_WRONG * 2):
        assert client.get("/").status_code == 401  # no password sent, so not a guess
    for _ in range(MAX_WRONG):
        assert client.get("/settings", headers=wrong).status_code == 401
    assert client.get("/settings", headers=AUTH).status_code == 429
    assert client.get("/settings", headers=AUTH, environ_base={"REMOTE_ADDR": "10.0.0.9"}).status_code == 200
    assert client.get("/health").status_code == 200


def test_a_block_ends_after_a_while():
    clock = [0]
    g = Guesses(lambda: clock[0])
    for _ in range(MAX_WRONG):
        g.add("a")
    assert g.blocked("a") and not g.blocked("b")
    clock[0] = 301
    assert not g.blocked("a")


def test_old_issues_are_deleted_and_numbers_go_on(paper, settings, now):
    paper.save_settings(replace(settings, keep_days=30))
    for days in (0, 1, 40):
        assert paper.tick(now + timedelta(days=days))
    assert [paper.issue(d)["number"] for d in paper.ids()] == [3]


def test_every_issue_is_kept_by_default(paper, settings, now):
    paper.save_settings(settings)
    for days in (0, 400):
        paper.tick(now + timedelta(days=days))
    assert [(i["number"], i["volume"]) for i in map(paper.issue, paper.ids())] == [(2, 3), (1, 1)]


def test_health_notices_a_stuck_clock(client, paper):
    import time
    paper.last_check = time.monotonic()
    assert client.get("/health").status_code == 200
    paper.last_check -= 1000
    assert client.get("/health").status_code == 503


def test_browser_stays_signed_in_until_the_password_changes(client, paper, tmp_path):
    first = client.get("/settings", headers=AUTH)
    assert "HttpOnly" in first.headers["Set-Cookie"] and "long-enough" not in first.headers["Set-Cookie"]
    again = client.get("/settings")  # no password this time
    assert again.status_code == 200 and "Set-Cookie" not in again.headers
    cookie = client.get_cookie("paper_login").value
    restarted = create_app(paper).test_client()
    restarted.set_cookie("paper_login", cookie)
    assert restarted.get("/settings").status_code == 200
    changed = create_app(Press(tmp_path, Secrets(password="another-one"))).test_client()
    changed.set_cookie("paper_login", cookie)
    assert changed.get("/settings").status_code == 401


def test_signed_in_browser_still_needs_the_page_token(client):
    client.get("/settings", headers=AUTH)
    assert client.post("/print").status_code == 400


def test_fake_and_old_login_cookies_are_refused(client, tmp_path):
    clock = [1000]
    remember = Remember(tmp_path / "login.key", "long-enough", lambda: clock[0])
    good = remember.cookie()
    assert remember.seconds_left(good) == REMEMBER_SECONDS
    clock[0] += REMEMBER_SECONDS
    assert remember.seconds_left(good) == 0
    for bad in ("", "x", "9999999999.", "9999999999." + good.split(".")[1], "\u00e9.\u00e9"):
        assert remember.seconds_left(bad) == 0
    client.set_cookie("paper_login", "9999999999.abc")
    assert client.get("/settings").status_code == 401


def test_cookie_is_https_only_behind_an_https_proxy(client):
    r = client.get("/settings", headers={**AUTH, "X-Forwarded-Proto": "https"})
    assert "Secure" in r.headers["Set-Cookie"]


def test_preview_shows_the_new_look_without_saving(client):
    t = token(client)
    client.post("/settings", headers=AUTH, data={**FORM, "token": t})
    page = client.post("/preview", headers=AUTH, data={**FORM, "theme": "salmon", "nameplate": "oldenglish", "token": t}).text
    assert "#fff1e5" in page and "font-family:'UnifrakturCook'" in page and "Nothing is saved yet" in page
    assert "/picture/salmon/clear.png" in page
    assert 'value="dark" checked' in client.get("/settings", headers=AUTH).text
    assert client.post("/preview", headers=AUTH, data=FORM).status_code == 400  # needs the page token
    assert "Not saved yet" in client.post("/preview", headers=AUTH, data={**FORM, "font": "x", "token": t}).text


def test_fonts_and_pictures_come_from_the_app(client):
    for name in FONT_FILES:
        r = client.get(f"/font/{name}.woff2", headers=AUTH)
        assert r.data.startswith(b"wOF2") and "max-age" in r.headers["Cache-Control"]
    for path in ("/font/nope.woff2", "/font/../config.woff2", "/picture/pink/clear.png", "/picture/light/fog.png"):
        assert client.get(path, headers=AUTH).status_code == 404
    page = client.get("/settings", headers=AUTH)
    assert "font-src 'self'" in page.headers["Content-Security-Policy"] and "no-store" in page.headers["Cache-Control"]
    assert "&#39;Playfair" not in page.text.split("</style>")[0]  # quotes must survive in the styles


def test_first_start_makes_the_data_folder(tmp_path):
    create_app(Press(tmp_path / "new" / "data", Secrets(password="long-enough")))
    assert (tmp_path / "new" / "data" / "login.key").exists()


def test_several_issues_a_day(paper, client, settings, now):
    paper.save_settings(replace(settings, times=["08:00", "14:00", "21:00"]))
    printed = [paper.tick(now + timedelta(hours=h)) for h in (0, 1, 6, 7, 13, 15)]
    assert printed == [True, False, True, False, True, False]
    assert paper.ids() == ["2026-12-25-2100", "2026-12-25-1400", "2026-12-25-0800"]
    assert [paper.issue(i)["number"] for i in paper.ids()] == [3, 2, 1]
    page = client.get("/archive", headers=AUTH).text
    assert "/issue/2026-12-25-1400" in page and "2:00 PM" in page
    assert "2:00 PM edition" in client.get("/issue/2026-12-25-1400", headers=AUTH).text


def test_missed_issues_are_not_printed_late_one_by_one(paper, settings, now):
    paper.save_settings(replace(settings, times=["08:00", "14:00", "21:00"]))
    assert paper.tick(now + timedelta(hours=14)) and not paper.tick(now + timedelta(hours=14))
    assert paper.ids() == ["2026-12-25-2100"]


def test_printing_before_the_first_time_does_not_replace_the_morning_issue(paper, settings, now):
    paper.save_settings(settings)
    paper.print_issue(now - timedelta(hours=2))
    assert paper.tick(now) and len(paper.ids()) == 2


def test_issues_from_the_one_a_day_version_still_open(paper, client, settings, now):
    paper.save_settings(settings)
    paper.issues.mkdir(parents=True, exist_ok=True)
    old = {k: v for k, v in sample_edition().items() if k not in ("time", "stocks", "stocks_from")}
    (paper.issues / "2026-12-25.json").write_text(press.json.dumps(old), encoding="utf-8")
    assert not paper.tick(now)  # that morning was already printed
    assert client.get("/issue/2026-12-25", headers=AUTH).status_code == 200 and "/issue/2026-12-25" in client.get("/archive", headers=AUTH).text
    assert paper.tick(now + timedelta(days=1)) and paper.issue("2026-12-26-0800")["number"] == 2


def test_unknown_stock_and_missing_key_are_explained(client, paper, monkeypatch):
    monkeypatch.setattr(sources, "stocks", lambda s, key: ([], ["NOPE"]))
    r = client.post("/settings", headers=AUTH, data={**FORM, "stocks": "nope", "stocks_from": "finnhub", "token": token(client)})
    assert "No price was found for NOPE" in r.text and "FINNHUB_API_KEY" in r.text and paper.settings.stocks_from == "yahoo"
