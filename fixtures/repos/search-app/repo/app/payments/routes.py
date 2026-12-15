"""Checkout and refund handlers."""

from app.config import load_settings
from app.notifications.email import send_email
from app.payments.gateway import PaymentGateway
from app.payments.retry import with_retry


def checkout(provider, order_id, amount, email):
    """Charge an order, retrying failed charges, and email a receipt."""
    gateway = PaymentGateway(provider)
    attempts = load_settings().retry_attempts
    charge_id = with_retry(lambda: gateway.charge(order_id, amount), attempts)
    send_email(email, "receipt", {"order": order_id, "amount": amount})
    return {"charge": charge_id}


def refund_order(provider, charge_id):
    """Refund a paid order."""
    return {"refunded": PaymentGateway(provider).refund(charge_id)}


HANDLERS = {"checkout": checkout, "refund": refund_order}
