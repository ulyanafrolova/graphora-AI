"""Login and logout handlers."""

from app.auth.passwords import verify_password
from app.auth.tokens import TokenValidator, issue_token
from app.config import load_settings
from app.users.repository import UserRepository


def login(email, password):
    """Log a user in: look the user up, check the password, return a new token."""
    settings = load_settings()
    user = UserRepository(settings.database_url).find_by_email(email)
    if user is None or not verify_password(password, user["password_hash"]):
        return {"error": "invalid email or password"}
    return {"token": issue_token(user["id"], settings.token_secret)}


def logout(token):
    """Log out: the token is checked; clients drop it on their side."""
    user_id = TokenValidator(load_settings().token_secret).validate(token)
    return {"ok": user_id is not None}


HANDLERS = {"login": login, "logout": logout}
