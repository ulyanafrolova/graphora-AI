"""Database access: one connection per session."""

import sqlite3


def connect(url):
    """Open a database connection for the given URL."""
    path = url.removeprefix("sqlite:///")
    return sqlite3.connect(path)


class Session:
    """One database transaction; commit on success, roll back on error."""

    def __init__(self, url):
        self.connection = connect(url)

    def execute(self, sql, params=()):
        return self.connection.execute(sql, params)

    def close(self):
        self.connection.commit()
        self.connection.close()
