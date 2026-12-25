"""Lays out an issue as HTML or plain text. Uses tables and inline styles because email apps need them."""
from datetime import date
from html import escape

from .config import is_web_url
from .picture import KINDS

SERIF = "Georgia,'Times New Roman',Times,serif"
THEMES = {
    "light": dict(bg="#e9e5db", paper="#faf7ef", ink="#1a1916", soft="#5f5a50", rule="#1a1916", hair="#b9b2a2"),
    "dark": dict(bg="#141413", paper="#1f1f1e", ink="#f2f0e9", soft="#a5a299", rule="#e6e3da", hair="#4a4944"),
}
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


def html(e, theme, picture, nav=""):
    """`picture` is the image address. `nav` is trusted HTML shown above the paper on the web."""
    c = THEMES[theme]
    f = f"font-family:{SERIF};color:{c['ink']};"
    soft = f"font-family:{SERIF};color:{c['soft']};font-size:12px;line-height:17px;"
    dash = f'<div style="width:56px;border-top:1px solid {c["rule"]};margin:12px auto;font-size:0;line-height:0">&nbsp;</div>'

    def label(text):
        return (f'<div style="{f}font-size:13px;line-height:18px;font-weight:bold;text-align:center;border-top:3px double {c["rule"]};'
                f'border-bottom:1px solid {c["rule"]};padding:5px 0;margin-bottom:12px">{text}</div>')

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
        return f'{escape(s["source"])} · <a href="{escape(link)}" target="_blank" rel="noopener noreferrer" style="color:{c["soft"]}">{words}</a>'

    def story(s):
        body = f'<p style="{f}font-size:15px;line-height:21px;margin:5px 0 0">{escape(s["summary"])}</p>' if s["summary"] else ""
        return (f'<h3 style="{f}font-size:19px;line-height:23px;margin:0 0 3px;font-weight:bold">{headline(s)}</h3>'
                f'<div style="{soft}">{source(s)}</div>{body}')

    def column(stories, empty):
        return dash.join(map(story, stories)) or f'<p style="{soft}text-align:center;margin:0">{empty}</p>'

    cell = f"border-bottom:1px solid {c['hair']};"
    day = "".join(
        f'<tr><td valign="top" style="{f}{cell}font-size:15px;line-height:20px;padding:9px 10px 9px 0;white-space:nowrap">{escape(x["time"])}</td>'
        f'<td valign="top" style="{f}{cell}font-size:15px;line-height:20px;padding:9px 0;font-weight:bold">{escape(x["title"])}</td>'
        f'<td valign="top" align="right" style="{soft}{cell}line-height:20px;padding:9px 0 9px 8px">{escape(x["place"])}</td></tr>'
        for x in e["events"]) or f'<tr><td align="center" style="{soft}">Nothing on the calendar.</td></tr>'

    w = e["weather"]
    forecast = f'{escape(w["summary"])}, {w["high"]}°' if w else "No forecast today."
    lead = e["lead"]
    front = ""
    if lead:
        deck = f'<div style="{f}font-size:20px;line-height:26px;font-style:italic;text-align:center">{escape(lead["deck"])}</div>' if lead.get("deck") else ""
        front = (f'<h2 class="banner" style="{f}font-size:44px;line-height:49px;margin:18px 0 8px;font-weight:bold;text-align:center">{headline(lead, True)}</h2>{deck}'
                 f'<p style="{f}font-size:16px;line-height:23px;margin:8px auto 4px;text-align:center;max-width:820px">{escape(lead["summary"])}</p>'
                 f'<div style="{soft}text-align:center;padding-bottom:16px">{source(lead)}</div>')
    notes = f'<div style="{f}font-size:14px;line-height:20px"><b>Also in the mail:</b> {escape(e["also"])}</div>' if e["also"] else ""
    if e["missing"]:
        notes += f'<div style="{soft}padding-top:6px"><b>Missing today:</b> {escape("; ".join(e["missing"]))}.</div>'
    notes += f'<div style="{soft}padding-top:6px">Weather data by <a href="https://open-meteo.com/" style="color:{c["soft"]}">Open-Meteo.com</a>.</div>'
    ear = f"border:1px solid {c['rule']};padding:7px 6px;text-align:center;{f}font-size:12px;line-height:16px;"
    strip = f"{f}font-size:13px;line-height:18px;padding:5px 0;"
    size = 72 if len(e["title"]) <= 16 else 52 if len(e["title"]) <= 24 else 32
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
@media (max-width:640px) {{
  .col {{ display:block !important; width:auto !important; padding:16px 0 6px !important; border:0 !important; }}
  .hide {{ display:none !important; }}
  .wx {{ display:block !important; width:auto !important; }}
  .name {{ display:block !important; width:auto !important; padding:0 0 10px !important; }}
  .title {{ font-size:{min(size, 38)}px !important; line-height:{min(size, 38) + 4}px !important; }}
  .banner {{ font-size:25px !important; line-height:30px !important; }}
  .page {{ padding:16px 16px 20px !important; }}
  .outer {{ padding:0 !important; }}
}}
</style></head>
<body style="margin:0;padding:0;background:{c['bg']}">{nav}
<table {TABLE} bgcolor="{c['bg']}"><tr><td class="outer" align="center" style="padding:0">
<table {TABLE} bgcolor="{c['paper']}" ><tr><td class="page" style="padding:22px 32px 26px">

<table {TABLE}><tr>
<td class="hide" width="150" valign="middle"><div style="{ear}">Mail, news, weather<br>and the day ahead,<br>on one page</div></td>
<td class="name" align="center" valign="middle" style="padding:0 12px"><h1 class="title" style="{f}font-size:{size}px;line-height:{size + 6}px;margin:0;font-weight:bold;letter-spacing:-1px">{escape(e["title"])}</h1></td>
<td class="wx" width="150" valign="middle"><div style="{ear}"><b>The Weather</b><br>{forecast}</div></td>
</tr></table>

<table {TABLE} style="margin-top:14px;border-top:1px solid {c['rule']};border-bottom:3px double {c['rule']}"><tr>
<td width="25%" style="{strip}">Vol. {roman(e["volume"])}, No. {e["number"]}</td><td align="center" style="{strip}">{long_date(e["date"])}</td><td width="25%" align="right" style="{strip}">{boxes}</td></tr></table>
{front}
<table {TABLE} style="border-top:1px solid {c['rule']}"><tr>
<td class="col" width="27%" valign="top" style="padding:16px 22px 0 0;border-right:1px solid {c['hair']}">{left}</td>
<td class="col" width="46%" valign="top" style="padding:16px 22px 0;border-right:1px solid {c['hair']}">
<img src="{escape(picture)}" width="360" alt="Halftone drawing. {KINDS[kind]}" style="display:block;width:100%;height:auto;border:1px solid {c['rule']}">
<div style="{f}font-size:14px;line-height:19px;text-align:center;padding:7px 0 16px">{KINDS[kind]}</div>
{agenda}</td>
<td class="col" width="27%" valign="top" style="padding:16px 0 0 22px">{right}</td>
</tr></table>

<table {TABLE} style="margin-top:20px;border-top:1px solid {c['rule']}"><tr><td style="padding-top:10px">{notes}</td></tr></table>

</td></tr></table></td></tr></table></body></html>"""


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
