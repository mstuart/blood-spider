"""Transactional seed leases. Only the coordinator or same-host processes open SQLite."""

from contextlib import closing, contextmanager
from hashlib import sha256
from itertools import groupby
import json
import os
import re
import secrets
import sqlite3
import time

from .plan import decode, encode, load_plan, normalize, MAX_ROWS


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
"""


def create_results(db):
    db.execute("""CREATE TABLE observations(
        key TEXT NOT NULL, data TEXT NOT NULL, source TEXT NOT NULL,
        priority INTEGER NOT NULL, occurrences INTEGER NOT NULL DEFAULT 1,
        PRIMARY KEY(key, data, source)
    ) WITHOUT ROWID""")
    db.execute("""CREATE TABLE results(
        key TEXT PRIMARY KEY, variants INTEGER NOT NULL, duplicates INTEGER NOT NULL
    ) WITHOUT ROWID""")
    db.execute("CREATE INDEX disputed ON results(key) WHERE variants>1")
    db.execute("PRAGMA user_version=1")


def observe(db, record, priority, origin=None):
    if (not isinstance(record, dict) or record.keys() != {"key", "source", "data"}
            or not isinstance(record["key"], str) or not record["key"]
            or not isinstance(record["data"], dict)):
        raise ValueError("invalid result")
    key, source = record["key"], record["source"]
    if normalize(source)[0] != origin and origin is not None:
        raise ValueError("invalid source origin")
    # Compare typed JSON after middleware, independent of object member order.
    data = json.dumps(record["data"], sort_keys=True, allow_nan=False,
                      ensure_ascii=False, separators=(",", ":"))
    repeated = db.execute("SELECT 1 FROM observations WHERE key=? AND data=? LIMIT 1",
                          (key, data)).fetchone() is not None
    db.execute("""INSERT INTO observations(key, data, source, priority) VALUES (?,?,?,?)
                  ON CONFLICT(key, data, source) DO UPDATE SET occurrences=occurrences+1,
                  priority=max(priority, excluded.priority)""", (key, data, source, priority))
    db.execute("""INSERT INTO results VALUES (?,?,?)
                  ON CONFLICT(key) DO UPDATE SET variants=variants+excluded.variants,
                  duplicates=duplicates+excluded.duplicates""", (key, not repeated, repeated))


def upgrade(db):
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version == 1:
        return
    if version != 0:
        raise ValueError("unsupported queue version")
    # The caller holds a write transaction. Avoid executescript, which can
    # commit before the last legacy row has been validated.
    expected = {"settings": "plan hooks",
                "seeds": "id url origin priority state attempts token deadline error filtered duplicates",
                "records": "key record"}
    for table, columns in expected.items():
        if [row["name"] for row in db.execute(f"PRAGMA table_info({table})")] != columns.split():
            raise ValueError("unrecognized queue schema")
    create_results(db)
    for key, raw in db.execute("SELECT key, record FROM records"):
        if not isinstance(raw, str):
            raise ValueError("invalid legacy record")
        record = decode(raw)
        if not isinstance(record, dict) or record.get("key") != key:
            raise ValueError("invalid legacy record")
        # Older versions didn't retain the originating seed's priority.
        observe(db, record, -1)
    db.execute("DROP TABLE records")


def conflict_count(db):
    return db.execute("SELECT count(*) FROM results WHERE variants>1").fetchone()[0]


def initialize(path, plan_path, hooks):
    plan, seeds = load_plan(plan_path)
    os.close(os.open(path, os.O_EXCL | os.O_CREAT | os.O_WRONLY, 0o600))
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript("BEGIN IMMEDIATE; " + DDL)
        create_results(db)
        db.execute("INSERT INTO settings VALUES (?, ?)", (encode(plan).decode(), hooks))
        db.executemany("INSERT INTO seeds(url, origin, priority) VALUES (?,?,?)", seeds)


class Queue:
    def __init__(self, path):
        self.uri = path.resolve(strict=True).as_uri() + "?mode=rw"
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            config, self.hooks = db.execute("SELECT plan, hooks FROM settings").fetchone()
            self.plan = decode(config)
            upgrade(db)
            # Existing queues have no proof of earlier completions. Leave
            # those seeds untouched and issue receipts only for new finishes.
            db.execute("""CREATE TABLE IF NOT EXISTS completion_receipts(
                          seed INTEGER PRIMARY KEY, digest BLOB NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS claim_receipts(
                          request BLOB PRIMARY KEY, seed INTEGER NOT NULL,
                          attempt INTEGER NOT NULL) WITHOUT ROWID""")
            # A retryable failure may be acknowledged after another worker
            # claims the same seed. Retain at most max_attempts digests per seed.
            db.execute("""CREATE TABLE IF NOT EXISTS failure_receipts(
                          seed INTEGER NOT NULL, attempt INTEGER NOT NULL, digest BLOB NOT NULL,
                          PRIMARY KEY(seed, attempt)) WITHOUT ROWID""")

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

    def claim(self, db, now, hooks, request=None):
        if self.hooks != hooks:
            raise ValueError("worker middleware differs from init")
        self.recover(db, now)
        if request is not None:
            # Keep one receipt per issued remote lease. Even after expiry,
            # a delayed copy must never claim a replacement or a second seed.
            prior = db.execute("""SELECT s.id, s.url, s.token, s.state, s.attempts, r.attempt
                                  FROM claim_receipts r JOIN seeds s ON s.id=r.seed
                                  WHERE r.request=?""", (request,)).fetchone()
            if prior:
                if prior["state"] != "leased" or prior["attempts"] != prior["attempt"]:
                    return {"wait": True}
                return dict(id=prior["id"], url=prior["url"], token=prior["token"], plan=self.plan)
        row = db.execute("""SELECT id, url, attempts FROM seeds WHERE state='queued' AND deadline<=?
                            AND origin NOT IN (SELECT origin FROM seeds WHERE state='leased'
                                               GROUP BY origin HAVING count(*) >= ?)
                            ORDER BY priority DESC, id LIMIT 1""",
                         (now, self.plan["per_origin"])).fetchone()
        if row is None:
            if db.execute("SELECT 1 FROM seeds WHERE state IN ('leased','queued') LIMIT 1").fetchone():
                return {"wait": True}
            failed = db.execute("SELECT count(*) FROM seeds WHERE state='failed'").fetchone()[0]
            conflicts = conflict_count(db)
            return {"failed": failed, "conflicts": conflicts} if conflicts else {"failed": failed}
        token = secrets.token_hex(24)
        db.execute("""UPDATE seeds SET state='leased', attempts=attempts+1, token=?, deadline=?
                      WHERE id=?""", (token, now + self.plan["lease_seconds"], row["id"]))
        if request is not None:
            db.execute("INSERT INTO claim_receipts VALUES (?,?,?)",
                       (request, row["id"], row["attempts"] + 1))
        return dict(id=row["id"], url=row["url"], token=token, plan=self.plan)

    def call(self, action, message):
        if not isinstance(message, dict):
            raise ValueError("invalid coordinator request")
        # Bind the exact result or failure to the seed and lease without
        # retaining the token or copying the payload into the database.
        receipt = None
        if action in ("finish", "fail") and message.get("idempotent") is True:
            receipt = sha256(encode(message)).digest()
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            now = time.time()
            if action in ("claim", "retry-claim"):
                if action == "claim" and "request_id" not in message:
                    return self.claim(db, now, message["hooks"])
                request = message["request_id"]
                if not isinstance(request, str) or not re.fullmatch("[0-9a-f]{32}", request):
                    raise ValueError("invalid claim request ID")
                return self.claim(db, now, message["hooks"], bytes.fromhex(request))
            seed = db.execute("""SELECT * FROM seeds WHERE state='leased' AND id=? AND token=?
                                 AND deadline>?""", (message["id"], message["token"], now)).fetchone()
            if not seed:
                if receipt is not None and action == "fail":
                    # Confirm only the prior report. Never change a backoff,
                    # a replacement lease or its eventual result.
                    found = db.execute("SELECT 1 FROM failure_receipts WHERE seed=? AND digest=?",
                                       (message["id"], receipt)).fetchone()
                    return {"accepted": found is not None}
                if receipt is not None:
                    # A committed reply may arrive again after expiry. Only
                    # acknowledge it while the same seed is still complete.
                    found = db.execute("""SELECT 1 FROM completion_receipts r JOIN seeds s ON s.id=r.seed
                                          WHERE r.seed=? AND r.digest=? AND s.state='done'""",
                                       (message["id"], receipt)).fetchone()
                    return {"accepted": found is not None}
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
                if receipt is not None:
                    db.execute("INSERT INTO failure_receipts VALUES (?,?,?)",
                               (seed["id"], seed["attempts"], receipt))
            elif action == "finish":
                self.finish(db, seed, message)
                if receipt is not None:
                    db.execute("INSERT INTO completion_receipts VALUES (?,?)", (seed["id"], receipt))
                # Processing a large batch can itself exhaust the lease.
                if time.time() >= seed["deadline"]:
                    db.rollback()
                    return {"accepted": False}
            else:
                raise ValueError("unknown operation")
            return {"accepted": True}

    def finish(self, db, seed, message):
        records = message["records"]
        filtered = message["filtered"]
        # Even an all-filtered success must account for a native match.
        if (not isinstance(records, list) or type(filtered) is not int or
                filtered < 0 or not 1 <= len(records) + filtered <= MAX_ROWS):
            raise ValueError("invalid batch")
        for record in records:
            observe(db, record, seed["priority"], seed["origin"])
        db.execute("""UPDATE seeds SET state='done', token=NULL, error=NULL, filtered=?
                      WHERE id=?""", (filtered, seed["id"]))

    def status(self):
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            self.recover(db, time.time())
            counts = dict.fromkeys(("queued", "leased", "done", "failed"), 0)
            counts.update(db.execute("SELECT state,count(*) FROM seeds GROUP BY state"))
            counts["records"], counts["conflicts"], counts["duplicates"] = db.execute(
                "SELECT coalesce(sum(variants=1),0), coalesce(sum(variants>1),0), "
                "coalesce(sum(duplicates),0) FROM results").fetchone()
            counts["attempts"], counts["filtered"], legacy = db.execute(
                "SELECT sum(attempts), sum(filtered), sum(duplicates) FROM seeds").fetchone()
            if legacy:
                counts["legacy_duplicates"] = legacy
            counts["errors"] = [dict(row) for row in db.execute(
                "SELECT id,attempts,error FROM seeds WHERE state='failed' ORDER BY id LIMIT 20")]
            return counts

    def export(self, *, conflicts=False, stream=None):
        with self.connection() as db:
            # Read the exit status and rows from the same committed snapshot.
            db.execute("BEGIN")
            count = conflict_count(db)
            condition = "variants>1" if conflicts else "variants=1"
            rows = db.execute(f"""SELECT key, source, data, occurrences, priority FROM observations
                                  WHERE EXISTS (SELECT 1 FROM results
                                                WHERE results.key=observations.key AND {condition})
                                  ORDER BY key, data, source""")
            if not conflicts:
                # max keeps the first URL on a priority tie. Each exported
                # key has exactly one data value and sources are in URL order.
                rows = (max(group, key=lambda row: row["priority"])
                        for _, group in groupby(rows, key=lambda row: row["key"]))
            for row in rows:
                data = decode(row["data"])
                if not isinstance(data, dict):
                    raise ValueError("invalid stored record")
                result = dict(key=row["key"], source=row["source"], data=data)
                if conflicts:
                    result["occurrences"] = row["occurrences"]
                print(encode(result).decode(), file=stream)
            return count
