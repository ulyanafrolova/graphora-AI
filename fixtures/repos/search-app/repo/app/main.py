"""Entry point: builds the application and registers the routes."""

from app.auth import routes as auth_routes
from app.config import load_settings
from app.payments import routes as payment_routes


def create_app():
    """Load the settings and collect the route handlers of every module."""
    settings = load_settings()
    handlers = {}
    handlers.update(auth_routes.HANDLERS)
    handlers.update(payment_routes.HANDLERS)
    return {"settings": settings, "handlers": handlers}


if __name__ == "__main__":
    create_app()
