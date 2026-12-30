"""Transactional seed leases. Only the coordinator or same-host processes open SQLite."""

from contextlib import closing, contextmanager
import json
import os
import secrets
import sqlite3
import time

from .plan import encode, load_plan, normalize, MAX_ROWS


DDL = """
CREATE TABLE settings(plan TEXT NOT NULL, hooks TEXT NOT NULL);
CREATE TABLE seeds(
    id INTEGER PRIMARY KEY, url TEXT UNIQUE NOT NULL, origin TEXT NOT NULL,
    priority INTEGER NOT NULL, state TEXT NOT NULL DEFAULT 'queued',
    attempts INTEGER NOT NULL DEFAULT 0, token TEXT, deadline REAL NOT NULL DEFAULT 0,
    error TEXT, filtered INTEGER DEFAULT 0, duplicates INTEGER DEFAULT 0
);
CREATE INDEX ordering ON seeds(state, priority DESC, id);
CREATE INDEX active ON seeds(state, origin, deadline);
CREATE TABLE records(key TEXT PRIMARY KEY, record TEXT NOT NULL);
"""


def initialize(path, plan_path, hooks):
    plan, seeds = load_plan(plan_path)
    os.close(os.open(path, os.O_EXCL | os.O_CREAT | os.O_WRONLY, 0o600))
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript("BEGIN IMMEDIATE; " + DDL)
        db.execute("INSERT INTO settings VALUES (?, ?)", (encode(plan).decode(), hooks))
        db.executemany("INSERT INTO seeds(url, origin, priority) VALUES (?,?,?)", seeds)


class Queue:
    def __init__(self, path):
        self.uri = path.resolve(strict=True).as_uri() + "?mode=rw"
        with self.connection() as db:
            config, self.hooks = db.execute("SELECT plan, hooks FROM settings").fetchone()
            self.plan = json.loads(config)

    @contextmanager
    def connection(self):
        with closing(sqlite3.connect(self.uri, uri=True, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            yield db

    def enqueue(self, seeds):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            db.executemany("""INSERT INTO seeds(url, origin, priority) VALUES (?,?,?)
                              ON CONFLICT(url) DO UPDATE SET priority=excluded.priority
                              WHERE state='queued' AND priority<excluded.priority""", seeds)
            if db.execute("SELECT count(*) FROM seeds").fetchone()[0] > 100000:
                raise ValueError("queue exceeds 100000 distinct seeds")

    def recover(self, db, now):
        db.execute("""UPDATE seeds SET state=CASE WHEN attempts >= ? THEN 'failed' ELSE 'queued' END,
                      token=NULL, error='lease expired' WHERE state='leased' AND deadline<=?""",
                   (self.plan["max_attempts"], now))

    def claim(self, db, now, hooks):
        if self.hooks != hooks:
            raise ValueError("worker middleware differs from init")
        self.recover(db, now)
        row = db.execute("""SELECT id, url FROM seeds WHERE state='queued' AND deadline<=?
                            AND origin NOT IN (SELECT origin FROM seeds WHERE state='leased'
                                               GROUP BY origin HAVING count(*) >= ?)
                            ORDER BY priority DESC, id LIMIT 1""",
                         (now, self.plan["per_origin"])).fetchone()
        if row is None:
            if db.execute("SELECT 1 FROM seeds WHERE state IN ('leased','queued') LIMIT 1").fetchone():
                return {"wait": True}
            failed = db.execute("SELECT count(*) FROM seeds WHERE state='failed'").fetchone()[0]
            return {"failed": failed}
        token = secrets.token_hex(24)
        db.execute("""UPDATE seeds SET state='leased', attempts=attempts+1, token=?, deadline=?
                      WHERE id=?""", (token, now + self.plan["lease_seconds"], row["id"]))
        return dict(row, token=token, plan=self.plan)

    def call(self, action, message):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            now = time.time()
            if action == "claim":
                return self.claim(db, now, message["hooks"])
            seed = db.execute("""SELECT * FROM seeds WHERE state='leased' AND id=? AND token=?
                                 AND deadline>?""", (message["id"], message["token"], now)).fetchone()
            if not seed:
                return {"accepted": False}
            if action == "renew":
                db.execute("UPDATE seeds SET deadline=? WHERE id=?",
                           (now + self.plan["lease_seconds"], seed["id"]))
            elif action == "fail":
                retry = message["retry"] is True and seed["attempts"] < self.plan["max_attempts"]
                delay = min(60, 2 ** (seed["attempts"] - 1))
                db.execute("""UPDATE seeds SET state=?, token=NULL, error=?, deadline=? WHERE id=?""",
                           ("queued" if retry else "failed", message["error"][:256],
                            now + delay, seed["id"]))
            elif action == "finish":
                self.finish(db, seed, message)
            else:
                raise ValueError("unknown operation")
            return {"accepted": True}

    def finish(self, db, seed, message):
        records = message["records"]
        filtered = message["filtered"]
        if (not isinstance(records, list) or type(filtered) is not int or
                filtered < 0 or len(records) + filtered > MAX_ROWS):
            raise ValueError("invalid batch")
        duplicates = 0
        for record in records:
            key = record["key"]
            if (not isinstance(key, str) or not key or not isinstance(record["data"], dict)
                    or normalize(record["source"])[0] != seed["origin"]):
                raise ValueError("invalid result")
            saved = db.execute("INSERT INTO records VALUES (?,?) ON CONFLICT(key) DO NOTHING",
                               (key, encode(record).decode()))
            duplicates += 1 - saved.rowcount
        db.execute("""UPDATE seeds SET state='done', token=NULL, error=NULL, filtered=?, duplicates=?
                      WHERE id=?""", (filtered, duplicates, seed["id"]))

    def status(self):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            self.recover(db, time.time())
            counts = dict.fromkeys(("queued", "leased", "done", "failed"), 0)
            counts.update(db.execute("SELECT state,count(*) FROM seeds GROUP BY state"))
            counts["records"] = db.execute("SELECT count(*) FROM records").fetchone()[0]
            counts.update(dict(db.execute("""SELECT sum(attempts) attempts, sum(filtered) filtered,
                                             sum(duplicates) duplicates FROM seeds""").fetchone()))
            counts["errors"] = [dict(row) for row in db.execute(
                "SELECT id,attempts,error FROM seeds WHERE state='failed' ORDER BY id LIMIT 20")]
            return counts

    def export(self):
        with self.connection() as db:
            for row in db.execute("SELECT record FROM records ORDER BY key"):
                print(row[0])
