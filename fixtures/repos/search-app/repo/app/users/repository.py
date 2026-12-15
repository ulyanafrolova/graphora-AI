"""Reads and writes user accounts in the database."""

from app.auth.passwords import hash_password
from app.db import Session


class UserRepository:
    """User accounts by email."""

    def __init__(self, url):
        self.url = url

    def find_by_email(self, email):
        session = Session(self.url)
        row = session.execute("SELECT id, password_hash FROM users WHERE email = ?", (email,)).fetchone()
        session.close()
        return None if row is None else {"id": row[0], "password_hash": row[1]}

    def create(self, email, password):
        session = Session(self.url)
        session.execute("INSERT INTO users (email, password_hash) VALUES (?, ?)", (email, hash_password(password)))
        session.close()
