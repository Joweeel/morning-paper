"""Turns untrusted text from mail and feeds into short, plain text."""
import re
from html.parser import HTMLParser


class _Text(HTMLParser):
    SKIP = {"script", "style", "head", "title", "template"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skipping = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skipping += 1
        elif tag in {"p", "br", "div", "td", "tr", "li", "h1", "h2", "h3"}:
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skipping:
            self.skipping -= 1

    def handle_data(self, data):
        if not self.skipping:
            self.parts.append(data)


def squash(text):
    # Zero-width characters are used in marketing mail to pad the preview.
    return re.sub(r"\s+", " ", re.sub(r"[\u00ad\u034f\u200b-\u200f\u2060\ufeff]", "", text)).strip()


def html_to_text(html):
    parser = _Text()
    parser.feed(html)
    parser.close()
    return squash("".join(parser.parts))


def clean(text):
    """Drops links and hides sign-in codes and card-length numbers."""
    text = re.sub(r"(?:https?://|www\.)\S+", "", text)
    text = re.sub(r"\b\d(?:[ -]?\d){11,18}\b", "[number hidden]", text)
    if re.search(r"\b(code|passcode|otp|pin|verification)\b", text, re.I):
        text = re.sub(r"\b(?!(?:19|20)\d\d\b)\d{3}[ -]?\d{1,5}\b", "[code hidden]", text)
    return squash(text)


def clip(text, limit):
    text = squash(text)
    if len(text) <= limit:
        return text
    return text[: limit + 1].rsplit(" ", 1)[0][:limit].rstrip(" ,;:.") + "…"
