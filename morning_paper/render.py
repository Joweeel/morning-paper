"""Lays out an issue as HTML or plain text. Uses tables and inline styles because email apps need them."""
from datetime import date, datetime
from html import escape

from .config import STOCK_SOURCES, is_web_url
from .look import look
from .picture import KINDS

TABLE = 'role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"'


def roman(number):
    out = ""
    for value, letters in ((100, "C"), (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        out += letters * (number // value)
        number %= value
    return out


def long_date(iso):
    d = date.fromisoformat(iso)
    return f"{d:%A, %B} {d.day}, {d.year}"


def clock(time):
    """Turns 14:00 into 2:00 PM."""
    hour, minute = time.split(":")
    return f"{int(hour) % 12 or 12}:{minute} {'AM' if int(hour) < 12 else 'PM'}"


def when(e):
    return long_date(e["date"]) + (f", {clock(e['time'])}" if e.get("time") else "")


def same_mail(e):
    """Says that the mail page was used again, and since when."""
    if not e.get("same_mail_since"):
        return ""
    made = datetime.fromisoformat(e["same_mail_since"])
    day = "" if made.date().isoformat() == e["date"] else f" on {made:%A}"
    return f"No new mail since {clock(f'{made:%H:%M}')}{day}, so the mail page is the same."


def picture_kind(e):
    return (e["weather"] or {}).get("kind", "clear")


def html(e, settings, picture, nav="", fonts=""):
    """`picture` is the image address. `nav` and `fonts` are trusted HTML and CSS, used on the web but not in emails."""
    c = look(settings)
    px = lambda n: round(n * c["scale"])
    size = lambda font, line: f"font-size:{px(font)}px;line-height:{px(line)}px;"
    f = f"font-family:{c['body']};color:{c['ink']};"
    head = f"font-family:{c['head']};color:{c['ink']};font-weight:bold;"
    small = f"font-family:{c['small']};color:{c['soft']};{size(12, 17)}"
    dash = f'<div style="border-top:1px solid {c["hair"]};margin:14px 0;font-size:0;line-height:0">&nbsp;</div>'

    def label(text):
        return (f'<div style="font-family:{c["small"]};color:{c["accent"]};{size(12, 18)}font-weight:bold;letter-spacing:1.5px;text-transform:uppercase;'
                f'border-top:3px solid {c["rule"]};border-bottom:1px solid {c["hair"]};padding:7px 0;margin-bottom:14px">{text}</div>')

    def headline(s, upper=False):
        text = escape(s["headline"].upper() if upper else s["headline"])
        link = s.get("link", "")
        if is_web_url(link):
            return f'<a href="{escape(link)}" target="_blank" rel="noopener noreferrer" style="color:{c["ink"]};text-decoration:none">{text}</a>'
        return text

    def source(s):
        link = s.get("link", "")
        if not is_web_url(link):
            return escape(s["source"])
        words = "Open email" if link.startswith("https://mail.google.com/") else "Read more"
        return f'{escape(s["source"])} · <a href="{escape(link)}" target="_blank" rel="noopener noreferrer" style="color:{c["accent"]}">{words}</a>'

    def story(s, font=20):
        body = f'<p style="{f}{size(15, 22)}margin:6px 0 0">{escape(s["summary"])}</p>' if s["summary"] else ""
        return (f'<h3 class="head" style="{head}{size(font, font + 5)}margin:0 0 4px">{headline(s)}</h3>'
                f'<div style="{small}">{source(s)}</div>{body}')

    def column(stories, empty):
        return dash.join(map(story, stories)) or f'<p style="{small}margin:0">{empty}</p>'

    cell = f"border-bottom:1px solid {c['hair']};"
    day = "".join(
        f'<tr><td valign="top" width="1" style="{small}{cell}{size(13, 22)}padding:10px 18px 10px 0;white-space:nowrap">{escape(x["time"])}</td>'
        f'<td valign="top" style="{f}{cell}{size(16, 22)}padding:10px 0;font-weight:bold">{escape(x["title"])}</td>'
        f'<td valign="top" align="right" style="{small}{cell}{size(13, 22)}padding:10px 0 10px 8px">{escape(x["place"])}</td></tr>'
        for x in e["events"]) or f'<tr><td style="{small}">Nothing on the calendar.</td></tr>'

    w = e["weather"]
    forecast = f'{escape(w["summary"])}, {w["high"]}°' if w else "No forecast today."
    lead = e["lead"]
    front = ""
    if lead:
        deck = f'<div class="head" style="{f}{size(21, 28)}font-style:italic;text-align:center">{escape(lead["deck"])}</div>' if lead.get("deck") else ""
        front = (f'<h2 class="banner head" style="{head}{size(46, 53)}margin:24px auto 10px;text-align:center;max-width:1100px">{headline(lead, c["caps"])}</h2>{deck}'
                 f'<p class="head" style="{f}{size(17, 26)}margin:10px auto 6px;text-align:center;max-width:720px">{escape(lead["summary"])}</p>'
                 f'<div style="{small}text-align:center;padding-bottom:22px">{source(lead)}</div>')
    notes = f'<div style="{f}{size(14, 21)}"><b>Also in the mail:</b> {escape(e["also"])}</div>' if e["also"] else ""
    if same_mail(e):
        notes += f'<div style="{small}padding-top:6px">{same_mail(e)}</div>'
    if e["missing"]:
        notes += f'<div style="{small}padding-top:6px"><b>Missing today:</b> {escape("; ".join(e["missing"]))}.</div>'
    notes += f'<div style="{small}padding-top:6px">Weather data by <a href="https://open-meteo.com/" style="color:{c["soft"]}">Open-Meteo.com</a>.</div>'
    ticker = ""
    if e.get("stocks"):
        def share(s):
            sign, color = ("▲", c["up"]) if s["change"] > 0 else ("▼", c["down"]) if s["change"] < 0 else ("", c["soft"])
            name = f'<b style="color:{c["ink"]}">{escape(s["symbol"])}</b>'
            if is_web_url(s.get("link", "")):
                name = f'<a href="{escape(s["link"])}" target="_blank" rel="noopener noreferrer" style="text-decoration:none">{name}</a>'
            return (f'<span style="display:inline-block;white-space:nowrap;padding:2px 16px">{name} {escape(s["price"])} '
                    f'<span style="color:{color}">{sign} {abs(s["change"]):.2f}%</span></span>')
        ticker = f'<div style="{small}{size(13, 20)}text-align:center;padding:7px 0;border-bottom:1px solid {c["hair"]}">{" ".join(map(share, e["stocks"]))}</div>'
        origin = STOCK_SOURCES.get(e.get("stocks_from"), "").split(" (")[0]
        notes += f'<div style="{small}padding-top:6px">Stock prices from {origin}. They can be delayed.</div>'
    ear = f"border:1px solid {c['hair']};padding:9px 8px;text-align:center;{small}"
    strip = f"{small}padding:8px 0;"
    plate = 76 if len(e["title"]) <= 18 else 52 if len(e["title"]) <= 26 else 32
    kind = picture_kind(e)
    boxes = f"{e['inboxes']} inbox{'' if e['inboxes'] == 1 else 'es'}" if e["inboxes"] else "Morning edition"
    if e.get("time"):
        boxes = f"{clock(e['time'])} edition"
    # The side column holds ten messages, or six so it ends level with the news when there are more. A longer list goes on in its own section across the page.
    beside, below = (e["mail"][:6], e["mail"][6:]) if len(e["mail"]) > 10 else (e["mail"], [])
    more = ""
    if below:
        deep = -(-len(below) // 4)
        cells = "".join(f'<td class="col" width="25%" valign="top" style="padding:0 {0 if n == 3 else 18}px 0 {18 if n else 0}px;'
                        f'{"" if n == 3 else "border-right:1px solid " + c["hair"]}">{dash.join(story(s, 17) for s in below[n * deep:(n + 1) * deep])}</td>' for n in range(4))
        more = f'<div style="padding-top:28px">{label("More Mail")}</div><table {TABLE}><tr>{cells}</tr></table>'
    if e["inboxes"]:
        left, right = label("The Mail") + column(beside, "No other mail to report."), label("The News") + column(e["news"], "No other news today.")
    else:  # no inbox connected, so news takes both columns
        half = (len(e["news"]) + 1) // 2
        left, right = label("The News") + column(e["news"][:half], "No other news today."), label("More News") + column(e["news"][half:], "")
    agenda = f"{label('The Day Ahead')}<table {TABLE}>{day}</table>" if e["calendars"] else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(e["title"])}, {when(e)}</title>
<style>
{fonts}
:root {{ color-scheme:{c['scheme']}; }}
body {{ font-variant-numeric:lining-nums; }}
.head {{ text-wrap:balance; }} p {{ text-wrap:pretty; }}
.head a:hover {{ text-decoration:underline !important; text-decoration-thickness:1px !important; text-underline-offset:3px; }}
@media (max-width:640px) {{
  .col {{ display:block !important; width:auto !important; padding:18px 0 6px !important; border:0 !important; }}
  .hide {{ display:none !important; }}
  .wx {{ display:block !important; width:auto !important; }}
  .name {{ display:block !important; width:auto !important; padding:0 0 12px !important; }}
  .title {{ font-size:{min(plate, 40)}px !important; line-height:{min(plate, 40) + 6}px !important; }}
  .banner {{ font-size:{px(27)}px !important; line-height:{px(33)}px !important; }}
  .page {{ padding:16px 16px 20px !important; }}
}}
</style></head>
<body style="margin:0;padding:0;background:{c['paper']}">{nav}
<table {TABLE} bgcolor="{c['paper']}"><tr><td class="page" style="padding:26px 40px 32px">

<table {TABLE}><tr>
<td class="hide" width="160" valign="middle"><div style="{ear}">Mail, news, weather<br>and the day ahead</div></td>
<td class="name" align="center" valign="middle" style="padding:0 12px"><h1 class="title" style="font-family:{c['plate']};color:{c['ink']};font-size:{plate}px;line-height:{plate + 10}px;margin:0;font-weight:bold;letter-spacing:{'0' if c['old'] else '-1px'}">{escape(e["title"])}</h1></td>
<td class="wx" width="160" valign="middle"><div style="{ear}"><b style="color:{c['accent']}">The Weather</b><br>{forecast}</div></td>
</tr></table>

<table {TABLE} style="margin-top:16px;border-top:1px solid {c['rule']};border-bottom:3px double {c['rule']}"><tr>
<td width="25%" style="{strip}">Vol. {roman(e["volume"])}, No. {e["number"]}</td><td align="center" style="{strip}color:{c['ink']}">{long_date(e["date"])}</td><td width="25%" align="right" style="{strip}">{boxes}</td></tr></table>
{ticker}{front}
<table {TABLE} style="border-top:1px solid {c['hair']}"><tr>
<td class="col" width="27%" valign="top" style="padding:22px 26px 0 0;border-right:1px solid {c['hair']}">{left}</td>
<td class="col" width="46%" valign="top" style="padding:22px 26px 0;border-right:1px solid {c['hair']}">
<img src="{escape(picture)}" width="360" alt="Halftone drawing. {KINDS[kind]}" style="display:block;width:100%;height:auto">
<div style="{small}padding:8px 0 22px">{KINDS[kind]}</div>
{agenda}</td>
<td class="col" width="27%" valign="top" style="padding:22px 0 0 26px">{right}</td>
</tr></table>
{more}

<table {TABLE} style="margin-top:26px;border-top:3px solid {c['rule']}"><tr><td style="padding-top:12px">{notes}</td></tr></table>

</td></tr></table></body></html>"""


def text(e):
    lines = [e["title"].upper(), f"Vol. {roman(e['volume'])}, No. {e['number']} | {when(e)}"]
    if w := e["weather"]:
        lines.append(f"Weather: {w['summary']}, high {w['high']}.")

    if e.get("stocks"):
        lines.append("Stocks: " + ", ".join(f"{s['symbol']} {s['price']} ({s['change']:+.2f}%)" for s in e["stocks"]))

    def story(s):
        return ["", s["headline"], f"  {s['source']}", f"  {s['summary']}"] + ([f"  {s['link']}"] if s.get("link") else [])

    if lead := e["lead"]:
        lines += story({**lead, "headline": lead["headline"].upper()})
    for name, stories in (("THE MAIL", e["mail"]), ("THE NEWS", e["news"])):
        if stories:
            lines += ["", f"--- {name} ---"] + [line for s in stories for line in story(s)]
    if e["events"]:
        lines += ["", "--- THE DAY AHEAD ---"] + [f"{x['time']}  {x['title']}" + (f" ({x['place']})" if x["place"] else "") for x in e["events"]]
    if e["also"]:
        lines += ["", f"Also in the mail: {e['also']}"]
    if same_mail(e):
        lines += ["", same_mail(e)]
    if e["missing"]:
        lines += ["", f"Missing today: {'; '.join(e['missing'])}."]
    return "\n".join(lines) + "\n"
