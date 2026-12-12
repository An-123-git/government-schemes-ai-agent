"""Persistent memory: each person (by name + PIN) keeps their profile and full chat history in SQLite,
so everything is still there after the browser or app is closed."""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime

DB_PATH = os.environ.get("HAQ_DB_PATH", os.path.join(os.path.dirname(__file__), "data", "haq_memory.db"))


def _conn():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    c = sqlite3.connect(DB_PATH, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS users (
        user_key TEXT PRIMARY KEY, display_name TEXT NOT NULL, pin_salt TEXT NOT NULL, pin_hash TEXT NOT NULL,
        profile TEXT NOT NULL DEFAULT '{}', pending_field TEXT, created_at TEXT NOT NULL, last_seen TEXT NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_key TEXT NOT NULL, role TEXT NOT NULL,
        content TEXT NOT NULL, created_at TEXT NOT NULL)""")
    c.execute("CREATE INDEX IF NOT EXISTS idx_msg_user ON messages(user_key, id)")
    return c


@contextmanager
def _db():
    c = _conn()
    try:
        yield c
        c.commit()
    finally:
        c.close()


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def user_key(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip().lower())


def _hash(pin: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), salt.encode(), 120_000).hex()


def login(name: str, pin: str, mode: str = "auto"):
    """Returns (user_dict, is_new) on success, or (None, error_message).

    mode: "signin" needs an existing account, "create" needs a new name, "auto" does either."""
    key = user_key(name)
    is_new, previous = False, None
    with _db() as c:
        row = c.execute("SELECT * FROM users WHERE user_key=?", (key,)).fetchone()
        if row is None and mode == "signin":
            return None, "No account found with this name. Tap \"Create account\" to make one."
        if row is not None and mode == "create":
            return None, "An account with this name already exists. Sign in, or add your surname to make a new one."
        if row is None:
            is_new = True
            salt = secrets.token_hex(8)
            c.execute("INSERT INTO users VALUES (?,?,?,?,?,?,?,?)",
                      (key, name.strip().title(), salt, _hash(pin, salt), "{}", None, _now(), _now()))
        elif not secrets.compare_digest(row["pin_hash"], _hash(pin, row["pin_salt"])):
            return None, "Wrong PIN for this name. Please try again."
        else:
            previous = row["last_seen"]
            c.execute("UPDATE users SET last_seen=? WHERE user_key=?", (_now(), key))
    u = get_user(key)
    u["previous_visit"] = previous
    return u, is_new


def get_user(key: str) -> dict:
    with _db() as c:
        row = c.execute("SELECT * FROM users WHERE user_key=?", (key,)).fetchone()
    return {"key": row["user_key"], "name": row["display_name"], "profile": json.loads(row["profile"]),
            "pending_field": row["pending_field"], "created_at": row["created_at"], "last_seen": row["last_seen"]}


def save_profile(key: str, profile: dict, pending_field=None):
    with _db() as c:
        c.execute("UPDATE users SET profile=?, pending_field=? WHERE user_key=?",
                  (json.dumps(profile), pending_field, key))


def add_message(key: str, role: str, content: str):
    with _db() as c:
        c.execute("INSERT INTO messages(user_key, role, content, created_at) VALUES (?,?,?,?)",
                  (key, role, content, _now()))


def get_messages(key: str, limit: int | None = None) -> list[dict]:
    with _db() as c:
        rows = c.execute("SELECT role, content, created_at FROM messages WHERE user_key=? ORDER BY id",
                         (key,)).fetchall()
    msgs = [dict(r) for r in rows]
    return msgs[-limit:] if limit else msgs


def stats(key: str) -> dict:
    with _db() as c:
        r = c.execute("SELECT COUNT(*) n, MIN(created_at) first, MAX(created_at) last FROM messages "
                      "WHERE user_key=?", (key,)).fetchone()
        days = c.execute("SELECT COUNT(DISTINCT substr(created_at,1,10)) FROM messages WHERE user_key=?",
                         (key,)).fetchone()[0]
    return {"messages": r["n"], "first": r["first"], "last": r["last"], "days": days}


def clear_chat(key: str):
    with _db() as c:
        c.execute("DELETE FROM messages WHERE user_key=?", (key,))


def delete_user(key: str):
    with _db() as c:
        c.execute("DELETE FROM messages WHERE user_key=?", (key,))
        c.execute("DELETE FROM users WHERE user_key=?", (key,))
