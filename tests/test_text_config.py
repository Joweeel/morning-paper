import pytest

from morning_paper.config import Secrets, load, save, validate
from morning_paper.text import clean, clip, html_to_text

FORM = {"title": "The Daily Sample", "theme": "dark", "writer": "none", "country": "us", "postal_code": "10001",
        "units": "fahrenheit", "time_1": "08:00", "timezone": "America/New_York", "feed_name_1": "Gazette",
        "feed_url_1": "https://news.example/rss", "caps": "on"}


def test_html_to_text_drops_scripts_and_styles():
    assert html_to_text("<style>x{}</style><p>Hi <b>you</b></p><script>bad()</script><p>Bye</p>") == "Hi you Bye"


def test_clean_removes_links_and_hides_codes_and_long_numbers():
    text = clean("Your code is 482913. Visit https://x.example/reset?t=1 card 4111 1111 1111 1111")
    assert "482913" not in text and "http" not in text and "4111" not in text


def test_clean_keeps_ordinary_numbers():
    assert clean("Due Jan. 8, 2027 for $1200") == "Due Jan. 8, 2027 for $1200"


def test_clip_ends_on_a_word():
    assert clip("one two three", 9) == "one two…"
    assert clip("short", 9) == "short"


def test_valid_form_round_trips(tmp_path):
    settings, errors = validate(FORM)
    assert errors == []
    save(tmp_path / "s.json", settings)
    assert load(tmp_path / "s.json") == settings
    assert settings.theme == "dark" and settings.country == "US" and len(settings.feeds) == 1


@pytest.mark.parametrize("field,value", [("theme", "pink"), ("font", "comic"), ("nameplate", "x"), ("text_size", "huge"), ("accent", "red"),
                                         ("accent", "#fff;}x"), ("writer", "gpt"), ("time_1", "25:00"), ("time_2", "8am"), ("time_1", ""), ("stocks", "AAPL, <b>"), ("stocks", "A B C D E F G H I J K L M"), ("stocks_from", "x"),
                                         ("timezone", "Mars/Base"), ("timezone", "../etc"), ("feed_url_1", "file:///etc/passwd"),
                                         ("feed_url_1", "javascript:alert(1)"), ("title", ""), ("country", "USA"),
                                         ("postal_code", "1&x=2")])
def test_bad_values_are_refused(field, value):
    assert validate({**FORM, field: value})[1]


def test_email_delivery_needs_an_address():
    assert validate({**FORM, "email_on": "on", "email_to": "nope"})[1]
    assert not validate({**FORM, "email_on": "on", "email_to": "a@example.com"})[1]
    assert validate({**FORM, "email_on": "on", "email_to": "a@example.com\nBcc: b@example.com"})[1]


def test_load_missing_file_is_none(tmp_path):
    assert load(tmp_path / "none.json") is None


def test_secrets_reads_numbered_inboxes_and_hides_them():
    s = Secrets.from_env({"PAPER_PASSWORD": "pw", "INBOX_1_USER": "a@example.com", "INBOX_1_PASSWORD": "hidden1",
                          "INBOX_2_USER": "b@example.com", "INBOX_2_PASSWORD": "hidden2", "INBOX_2_LABEL": "School inbox",
                          "INBOX_3_USER": "", "CALENDAR_1_URL": "https://c.example/secret.ics"})
    assert [i.label for i in s.inboxes] == ["Inbox 1", "School inbox"]
    assert s.inboxes[0].host == "imap.gmail.com"
    assert "hidden1" not in repr(s) and "secret.ics" not in repr(s)


def test_gmail_inbox_login_is_reused_for_the_email_copy():
    gmail = {"INBOX_1_USER": "a@gmail.com", "INBOX_1_PASSWORD": "app"}
    assert Secrets.from_env(gmail).smtp_user == "a@gmail.com" and Secrets.from_env(gmail).smtp_password == "app"
    assert Secrets.from_env({**gmail, "SMTP_USER": "b@gmail.com", "SMTP_PASSWORD": "x"}).smtp_user == "b@gmail.com"
    assert Secrets.from_env({**gmail, "INBOX_1_HOST": "imap.other.example"}).smtp_user == ""
    assert Secrets.from_env({**gmail, "SMTP_HOST": "smtp.other.example"}).smtp_user == ""


def test_other_ai_needs_a_key_or_its_own_address():
    assert not Secrets.from_env({}).ai_ready
    assert Secrets.from_env({"AI_API_KEY": "k"}).ai_url == "https://api.groq.com/openai/v1"
    local = Secrets.from_env({"AI_BASE_URL": "http://ollama:11434/v1/", "AI_MODEL": "m"})
    assert local.ai_ready and local.ai_url == "http://ollama:11434/v1" and local.ai_host == "ollama"


def test_known_home_pages_become_feeds():
    feed = lambda url: validate({**FORM, "feed_url_1": url})[0].feeds[0]["url"]
    assert "site:apnews.com" in feed("https://apnews.com") and feed("https://www.theguardian.com/").endswith("/us-news/rss")
    assert feed("https://www.theguardian.com/science/rss") == "https://www.theguardian.com/science/rss"


def test_settings_from_another_version_still_load(tmp_path):
    (tmp_path / "s.json").write_text('{"title": "Old", "retired_setting": 1}', encoding="utf-8")
    assert load(tmp_path / "s.json").title == "Old" and load(tmp_path / "s.json").keep_days == 0


def test_keep_days_takes_only_listed_choices():
    assert validate({**FORM, "keep_days": "90"})[0].keep_days == 90
    assert validate({**FORM, "keep_days": "-5"})[0].keep_days == 0


def test_times_and_stocks_are_tidied():
    s, errors = validate({**FORM, "time_1": "21:00", "time_3": "08:30", "time_4": "21:00", "stocks": " aapl, msft;^gspc aapl ", "mail_count": "20"})
    assert errors == [] and s.times == ["08:30", "21:00"] and s.stocks == ["AAPL", "MSFT", "^GSPC"] and s.mail_count == 20
    assert validate({**FORM, "mail_count": "9999"})[0].mail_count == 10


def test_one_issue_a_day_stays_one_after_an_update(tmp_path):
    (tmp_path / "s.json").write_text('{"time": "07:15"}', encoding="utf-8")
    assert load(tmp_path / "s.json").times == ["07:15"]
