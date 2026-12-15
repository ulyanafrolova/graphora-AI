# Architecture

## Layers

The app has three layers: routes take requests, services hold the rules, and repositories talk to the
database. Routes never open database sessions themselves.

## Database

One SQL database. `app.db.connect` opens a connection from `DATABASE_URL`; a `Session` wraps one
transaction and is closed at the end of every request.

## Email

Notifications go out by SMTP. Templates are plain text with `{name}` placeholders, filled in before sending.
