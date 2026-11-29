"""SQLite storage for the consent audit log and demo quiz results."""
import json
import sqlite3
import time
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "data" / "vanifin.db"


def _conn():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c


def init():
    with _conn() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS consents (
            id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, session_id TEXT, merchant_id TEXT, merchant_name TEXT,
            lang TEXT, engine TEXT, quote TEXT, verbal_ack TEXT, kfs_version TEXT, kfs_hash TEXT,
            otp_verified INTEGER, seconds_to_consent REAL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS quiz (
            id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, mode TEXT, lang TEXT, session_id TEXT,
            score INTEGER, total INTEGER, seconds REAL)""")


def add_consent(row: dict) -> int:
    row = {**row, "ts": time.time(), "quote": json.dumps(row["quote"], ensure_ascii=False)}
    cols = ",".join(row)
    with _conn() as c:
        cur = c.execute(f"INSERT INTO consents ({cols}) VALUES ({','.join('?' * len(row))})", list(row.values()))
        return cur.lastrowid


def add_quiz(row: dict):
    row = {**row, "ts": time.time()}
    with _conn() as c:
        c.execute(f"INSERT INTO quiz ({','.join(row)}) VALUES ({','.join('?' * len(row))})", list(row.values()))


def consents(limit: int = 50) -> list:
    with _conn() as c:
        rows = [dict(r) for r in c.execute("SELECT * FROM consents ORDER BY id DESC LIMIT ?", (limit,))]
    for r in rows:
        r["quote"] = json.loads(r["quote"])
    return rows


def quiz_summary() -> dict:
    with _conn() as c:
        rows = c.execute("""SELECT mode, COUNT(*) n, AVG(score * 1.0 / total) acc, AVG(seconds) secs
                            FROM quiz GROUP BY mode""").fetchall()
        recent = [dict(r) for r in c.execute("SELECT * FROM quiz ORDER BY id DESC LIMIT 20")]
    return {"by_mode": {r["mode"]: {"n": r["n"], "accuracy": round(r["acc"] * 100), "avg_seconds": round(r["secs"] or 0)}
                        for r in rows}, "recent": recent}


def reset():
    with _conn() as c:
        c.execute("DELETE FROM consents")
        c.execute("DELETE FROM quiz")
