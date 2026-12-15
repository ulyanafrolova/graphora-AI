"""Sends emails over SMTP from plain text templates."""

import smtplib

from app.config import load_settings

TEMPLATES = {
    "receipt": "Thank you for order {order}. We charged {amount}.",
    "welcome": "Welcome, {name}!",
}


def render_template(name, values):
    """Fill the {placeholders} of a template."""
    return TEMPLATES[name].format(**values)


def send_email(to, template, values):
    """Render a template and send it to one address."""
    body = render_template(template, values)
    with smtplib.SMTP(load_settings().smtp_host) as smtp:
        smtp.sendmail("shop@example.com", [to], body)
