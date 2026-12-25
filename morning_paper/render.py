"""Lays out an issue as HTML or plain text. Uses tables and inline styles because email apps need them."""
from datetime import date
from html import escape

from .config import is_web_url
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

    def story(s):
        body = f'<p style="{f}{size(15, 22)}margin:6px 0 0">{escape(s["summary"])}</p>' if s["summary"] else ""
        return (f'<h3 class="head" style="{head}{size(20, 25)}margin:0 0 4px">{headline(s)}</h3>'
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
    if e["missing"]:
        notes += f'<div style="{small}padding-top:6px"><b>Missing today:</b> {escape("; ".join(e["missing"]))}.</div>'
    notes += f'<div style="{small}padding-top:6px">Weather data by <a href="https://open-meteo.com/" style="color:{c["soft"]}">Open-Meteo.com</a>.</div>'
    ear = f"border:1px solid {c['hair']};padding:9px 8px;text-align:center;{small}"
    strip = f"{small}padding:8px 0;"
    plate = 76 if len(e["title"]) <= 18 else 52 if len(e["title"]) <= 26 else 32
    kind = picture_kind(e)
    boxes = f"{e['inboxes']} inbox{'' if e['inboxes'] == 1 else 'es'}" if e["inboxes"] else "Morning edition"
    if e["inboxes"]:
        left, right = label("The Mail") + column(e["mail"], "No other mail to report."), label("The News") + column(e["news"], "No other news today.")
    else:  # no inbox connected, so news takes both columns
        half = (len(e["news"]) + 1) // 2
        left, right = label("The News") + column(e["news"][:half], "No other news today."), label("More News") + column(e["news"][half:], "")
    agenda = f"{label('The Day Ahead')}<table {TABLE}>{day}</table>" if e["calendars"] else ""
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(e["title"])}, {long_date(e["date"])}</title>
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
{front}
<table {TABLE} style="border-top:1px solid {c['hair']}"><tr>
<td class="col" width="27%" valign="top" style="padding:22px 26px 0 0;border-right:1px solid {c['hair']}">{left}</td>
<td class="col" width="46%" valign="top" style="padding:22px 26px 0;border-right:1px solid {c['hair']}">
<img src="{escape(picture)}" width="360" alt="Halftone drawing. {KINDS[kind]}" style="display:block;width:100%;height:auto">
<div style="{small}padding:8px 0 22px">{KINDS[kind]}</div>
{agenda}</td>
<td class="col" width="27%" valign="top" style="padding:22px 0 0 26px">{right}</td>
</tr></table>

<table {TABLE} style="margin-top:26px;border-top:3px solid {c['rule']}"><tr><td style="padding-top:12px">{notes}</td></tr></table>

</td></tr></table></body></html>"""


def text(e):
    lines = [e["title"].upper(), f"Vol. {roman(e['volume'])}, No. {e['number']} | {long_date(e['date'])}"]
    if w := e["weather"]:
        lines.append(f"Weather: {w['summary']}, high {w['high']}.")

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
    if e["missing"]:
        lines += ["", f"Missing today: {'; '.join(e['missing'])}."]
    return "\n".join(lines) + "\n"
