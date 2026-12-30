"""Run with python3 -m pipeline from the Blood Spider directory."""

import argparse
import asyncio
from http.client import HTTPException
import json
from pathlib import Path
import sqlite3
import sys

from .plan import integer, read_json, seed_rows
from .remote import Remote, serve
from .store import Queue, initialize
from .worker import middleware, work


def main():
    parser = argparse.ArgumentParser(prog="python3 -m pipeline", description="Distribute Blood Spider seed crawls")
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="create a new queue from a JSON plan")
    init.add_argument("database", type=Path)
    init.add_argument("plan", type=Path)
    add = commands.add_parser("enqueue", help="append new seeds to an existing queue")
    add.add_argument("database", type=Path)
    add.add_argument("seeds", type=Path, help="JSON array of seed objects")
    run = commands.add_parser("work", help="drain the queue")
    run.add_argument("database", type=Path, nargs="?")
    run.add_argument("--coordinator", metavar="URL", help="use the loopback coordinator instead of a database")
    run.add_argument("--workers", type=int, default=4, help="concurrent seed crawls (default 4)")
    run.add_argument("--timeout", type=int, default=600, help="seconds per seed (default 600)")
    run.add_argument("--persistent", action="store_true", help="reuse a native process per slot")
    run.add_argument("--idle-timeout", type=int, default=0, help="seconds to await new seeds after draining")
    run.add_argument("--spider", type=Path, default=Path("./spider"))
    for command in (init, run):
        command.add_argument("--middleware", type=Path, action="append", default=[],
                             help="trusted local Python module, repeat in execution order")
    for name, help_text in [("status", "show counts and the first 20 failures"),
                            ("export", "write uncontested records as JSON Lines"),
                            ("conflicts", "write all observations for disputed keys as JSON Lines")]:
        commands.add_parser(name, help=help_text).add_argument("database", type=Path)
    server = commands.add_parser("serve", help="serve leases and accept results on loopback")
    server.add_argument("database", type=Path)
    server.add_argument("--port", type=int, default=9786)
    args = parser.parse_args()
    if args.command == "work":
        if bool(args.database) == bool(args.coordinator):
            parser.error("supply either a database or --coordinator")
        integer(args.workers, 1, 32)
        integer(args.timeout, 1, 86400)
        integer(args.idle_timeout, 0, 86400)
        queue = Remote(args.coordinator) if args.coordinator else Queue(args.database)
        return asyncio.run(work(queue, args))
    if args.command == "init":
        initialize(args.database, args.plan, middleware(args.middleware)[0])
    queue = Queue(args.database)
    if args.command == "enqueue":
        queue.enqueue(seed_rows(read_json(args.seeds)))
    if args.command == "serve":
        serve(queue, integer(args.port, 0, 65535))
    elif args.command in ("export", "conflicts"):
        count = queue.export(conflicts=args.command == "conflicts")
        if count and args.command == "export":
            print(f"pipeline: excluded {count} disputed {'key' if count == 1 else 'keys'}. "
                  "Run python3 -m pipeline conflicts DATABASE.", file=sys.stderr)
        return int(bool(count))
    else:
        print(json.dumps(queue.status()))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except (ValueError, TypeError, OSError, sqlite3.Error, HTTPException, RecursionError) as exc:
        print(f"pipeline: {exc}", file=sys.stderr)
        sys.exit(2)
