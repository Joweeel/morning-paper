"""Optional email delivery. Off unless it is turned on in the settings."""
import smtplib
from email.message import EmailMessage

from . import render


def message(edition, settings, sender, to, picture):
    m = EmailMessage()
    m["Subject"] = f"{edition['title']}, {render.long_date(edition['date'])}"
    m["From"], m["To"] = sender, to
    m.set_content(render.text(edition))
    m.add_alternative(render.html(edition, settings, "cid:picture"), subtype="html")
    m.get_body(("html",)).add_related(picture, "image", "png", cid="<picture>", filename="picture.png", disposition="inline")
    return m


def send(secrets, mail):
    with smtplib.SMTP(secrets.smtp_host, secrets.smtp_port, timeout=30) as smtp:
        smtp.starttls()
        smtp.login(secrets.smtp_user, secrets.smtp_password)
        smtp.send_message(mail)
