# Search App

A small shop backend with a web client. It is the corpus of the Graphora search evaluation.

## Setup

Copy `.env.example` to `.env`, set `DATABASE_URL` and `SMTP_HOST`, then run `python -m app.main`.

## Authentication

Users log in with an email and a password. Passwords are stored as salted PBKDF2 hashes, never in plain text.
A successful login returns a signed token; every later request sends it back and the server checks its
signature and expiry.

## Payments

Orders are paid through the payment gateway. Failed charges are retried with exponential backoff, and a paid
order can be refunded.
