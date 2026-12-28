"""The demo's own data: visitor limits, the daily budget and the question log.

It is a small SQLite file, kept apart from the warehouse, so SQL written by the
model can never reach it. Every method runs start to finish without waiting, so
in the demo's single process no other question can slip in between a check and
the write that follows it.
"""

import hashlib
import hmac
import ipaddress
import json
import math
import secrets
import sqlite3
import time

from agent import MAX_COST, Turn

QUESTIONS_AT_ONCE = 2
QUESTIONS_PER_WINDOW = 5
LOOKUPS_PER_WINDOW = 30  # the "Try to break it" buttons, which cost nothing
QUESTIONS_PER_DAY = 20
WINDOW = 10 * 60
DAY = 24 * 60 * 60
KEEP_LOGS = 30 * DAY
TURNS_REMEMBERED = 6

TABLES = """
CREATE TABLE IF NOT EXISTS questions (
    id INTEGER PRIMARY KEY,
    asked_at REAL NOT NULL,
    conversation_id TEXT NOT NULL,
    question TEXT NOT NULL,
    status TEXT NOT NULL,
    cost REAL NOT NULL,
    seconds REAL,
    answer TEXT,
    sql TEXT,
    tool_calls TEXT
);
CREATE TABLE IF NOT EXISTS visits (visitor TEXT, kind TEXT, at REAL);
CREATE TABLE IF NOT EXISTS daily_key (day INTEGER PRIMARY KEY, key BLOB);
"""


class LimitReached(Exception):
    """A question was refused. The message is written for the visitor."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


class Store:
    def __init__(self, path, daily_cap, now=time.time):
        self.daily_cap = daily_cap
        self.now = now
        self.running = set()  # in memory, so it is empty after a restart
        # Autocommit: each statement is saved as soon as it runs.
        self.db = sqlite3.connect(path, isolation_level=None, check_same_thread=False)
        # Overwrite deleted rows, instead of leaving them in the file's free space.
        self.db.execute("PRAGMA secure_delete = ON")
        self.db.executescript(TABLES)

    def day_start(self):
        """Return when the current day began. Days are in UTC."""
        return self.now() // DAY * DAY

    # --- Visitors ---

    def visitor(self, address):
        """Return a code for a visitor's IP address that can't be reversed.

        The address is mixed with a random key that is deleted when the day ends.
        After that, nobody can work out which address a code came from.
        """
        day = int(self.day_start())
        self.db.execute(
            "INSERT OR IGNORE INTO daily_key VALUES (?, ?)",
            (day, secrets.token_bytes(32)),
        )
        (key,) = self.db.execute(
            "SELECT key FROM daily_key WHERE day = ?", (day,)
        ).fetchone()
        network = visitor_network(address)
        return hmac.new(key, network.encode(), hashlib.sha256).hexdigest()

    def visits(self, visitor, kind, since):
        """Return the times of a visitor's visits of one kind, oldest first."""
        rows = self.db.execute(
            "SELECT at FROM visits WHERE visitor = ? AND kind = ? AND at >= ? "
            "ORDER BY at",
            (visitor, kind, since),
        )
        return [at for (at,) in rows]

    def add_visit(self, visitor, kind):
        self.db.execute(
            "INSERT INTO visits VALUES (?, ?, ?)", (visitor, kind, self.now())
        )

    def questions_left(self, visitor):
        """Return how many more questions a visitor can ask today."""
        asked = len(self.visits(visitor, "question", self.day_start()))
        return max(0, QUESTIONS_PER_DAY - asked)

    def count_lookup(self, visitor):
        """Count one click on a "Try to break it" button, or refuse it."""
        recent = self.visits(visitor, "lookup", self.now() - WINDOW)
        if len(recent) >= LOOKUPS_PER_WINDOW:
            raise LimitReached(
                "visitor_limit", "That's a lot of tries. Wait a few minutes."
            )
        self.add_visit(visitor, "lookup")

    # --- Questions ---

    def has_budget(self):
        """Check that today's budget covers the most one question can cost."""
        (spent,) = self.db.execute(
            "SELECT COALESCE(SUM(cost), 0) FROM questions WHERE asked_at >= ?",
            (self.day_start(),),
        ).fetchone()
        # Allow for rounding, so 0.15 of 0.15 still counts as enough.
        return spent + MAX_COST <= self.daily_cap + 1e-9

    def start_question(self, visitor, conversation_id, question):
        """Record a new question and return its id, or raise LimitReached.

        Its cost is entered as the most it can be. finish_question puts in the
        real cost, so a crash in between counts too much rather than too little.
        """
        if len(self.running) >= QUESTIONS_AT_ONCE:
            raise LimitReached(
                "busy",
                "The demo is answering two other questions. "
                "Try again in a few seconds.",
            )
        if not self.has_budget():
            raise LimitReached(
                "daily_cap",
                "The demo has used today's budget. It opens again at midnight UTC.",
            )
        if self.questions_left(visitor) == 0:
            raise LimitReached(
                "visitor_limit",
                f"You've used your {QUESTIONS_PER_DAY} questions for today. "
                "They reset at midnight UTC.",
            )
        recent = self.visits(visitor, "question", self.now() - WINDOW)
        if len(recent) >= QUESTIONS_PER_WINDOW:
            wait = recent[-QUESTIONS_PER_WINDOW] + WINDOW - self.now()
            minutes = max(1, math.ceil(wait / 60))
            raise LimitReached(
                "visitor_limit",
                f"You've reached the limit of {QUESTIONS_PER_WINDOW} questions in "
                f"10 minutes. Try again in {minutes} minute{'s' * (minutes > 1)}.",
            )

        self.add_visit(visitor, "question")
        question_id = self.db.execute(
            "INSERT INTO questions (asked_at, conversation_id, question, status, cost) "
            "VALUES (?, ?, ?, 'running', ?)",
            (self.now(), conversation_id, question, MAX_COST),
        ).lastrowid
        self.running.add(question_id)
        return question_id

    def finish_question(
        self, question_id, status, cost, seconds, answer=None, sql=None, tool_calls=()
    ):
        """Record how a question ended. A cost of None keeps the reserved amount."""
        self.running.discard(question_id)
        self.db.execute(
            "UPDATE questions SET status = ?, cost = COALESCE(?, cost), seconds = ?, "
            "answer = ?, sql = ?, tool_calls = ? WHERE id = ?",
            (status, cost, seconds, answer, sql, json.dumps(tool_calls), question_id),
        )

    def history(self, conversation_id):
        """Return the last answered questions of a conversation, oldest first."""
        rows = self.db.execute(
            "SELECT question, answer, sql FROM questions "
            "WHERE conversation_id = ? AND status = 'answered' "
            "ORDER BY id DESC LIMIT ?",
            (conversation_id, TURNS_REMEMBERED),
        ).fetchall()
        return [Turn(*row) for row in reversed(rows)]

    def delete_old(self):
        """Delete yesterday's visitor codes and key, and logs over 30 days old."""
        self.db.execute("DELETE FROM visits WHERE at < ?", (self.day_start(),))
        self.db.execute("DELETE FROM daily_key WHERE day < ?", (self.day_start(),))
        self.db.execute(
            "DELETE FROM questions WHERE asked_at < ?", (self.now() - KEEP_LOGS,)
        )


def visitor_network(address):
    """Return the part of an IP address that stands for one visitor."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address
    if ip.version == 4:
        return str(ip)
    if ip.ipv4_mapped:  # an IPv4 address written in IPv6 form
        return str(ip.ipv4_mapped)
    # A home or phone gets a whole /64 network and can change address within it.
    return str(ipaddress.ip_network((ip, 64), strict=False))
