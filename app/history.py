"""Histórico de downloads em SQLite."""
import contextlib
import json
import sqlite3
import threading
import time

from . import paths

_lock = threading.Lock()


@contextlib.contextmanager
def _conn():
    """Conexão curta: confirma a transação e fecha o arquivo ao sair."""
    c = sqlite3.connect(paths.HISTORY_DB)
    c.row_factory = sqlite3.Row
    try:
        with c:
            yield c
    finally:
        c.close()


def init():
    with _lock, _conn() as c:
        c.execute(
            """CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                video_id TEXT, url TEXT, title TEXT, channel TEXT,
                thumbnail TEXT, duration INTEGER, filepath TEXT,
                mode TEXT, options TEXT, filesize INTEGER,
                created_at REAL
            )"""
        )


def add(entry: dict) -> int:
    with _lock, _conn() as c:
        cur = c.execute(
            """INSERT INTO history (video_id, url, title, channel, thumbnail, duration,
                filepath, mode, options, filesize, created_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (
                entry.get("video_id"), entry.get("url"), entry.get("title"),
                entry.get("channel"), entry.get("thumbnail"), entry.get("duration"),
                entry.get("filepath"), entry.get("mode"),
                json.dumps(entry.get("options") or {}, ensure_ascii=False),
                entry.get("filesize"), time.time(),
            ),
        )
        return cur.lastrowid


def list_entries(query: str = "", limit: int = 300) -> list[dict]:
    with _lock, _conn() as c:
        if query:
            like = f"%{query}%"
            rows = c.execute(
                "SELECT * FROM history WHERE title LIKE ? OR channel LIKE ? ORDER BY created_at DESC LIMIT ?",
                (like, like, limit),
            ).fetchall()
        else:
            rows = c.execute("SELECT * FROM history ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    out = []
    for r in rows:
        d = dict(r)
        try:
            d["options"] = json.loads(d.get("options") or "{}")
        except json.JSONDecodeError:
            d["options"] = {}
        out.append(d)
    return out


def delete(entry_id: int):
    with _lock, _conn() as c:
        c.execute("DELETE FROM history WHERE id = ?", (entry_id,))


def clear():
    with _lock, _conn() as c:
        c.execute("DELETE FROM history")
