"""Monitor a native frontier or stream its completed records through trusted plugins."""

import argparse
import asyncio
import json
import logging
import sys
import time
from contextlib import ExitStack
from pathlib import Path

from .export import export
from .monitor import read_counters, snapshot
from .server import serve
from .telemetry import Telemetry


def options():
    parser = argparse.ArgumentParser(description="Operate a Blood Spider frontier")
    commands = parser.add_subparsers(dest="mode", required=True)
    for mode, description in [
        ("monitor", "Print aggregate samples as JSON Lines"),
        ("serve", "Run a read-only dashboard on 127.0.0.1"),
        ("export", "Stream full frontier records through trusted plugins"),
    ]:
        command = commands.add_parser(mode, help=description)
        command.add_argument("directory", type=Path)
        command.add_argument("--spider", type=Path, default=Path(__file__).resolve().parents[1] / "spider")
        if mode == "export":
            command.add_argument(
                "--plugin",
                action="append",
                type=Path,
                default=[],
                help="trusted Python middleware path, repeatable",
            )
            continue
        command.add_argument("--interval", type=int, default=5, help="poll interval in seconds (1 to 3600)")
        command.add_argument("--pressure", type=Path, help="write a private CPU/RAM pressure file")
        command.add_argument("--otlp", help="local OTLP/HTTP endpoint http://127.0.0.1:PORT/v1/metrics")
        if mode == "monitor":
            command.add_argument("--once", action="store_true", help="exit after one sample")
        else:
            command.add_argument(
                "--port", type=int, default=9324, help="loopback port (0 assigns a free port)"
            )
    args = parser.parse_args()
    if not 1 <= getattr(args, "interval", 1) <= 3600 or not 0 <= getattr(args, "port", 0) <= 65535:
        parser.error("interval or port out of range")
    args.spider = args.spider.resolve()
    return args


def monitor(args):
    with ExitStack() as stack:
        telemetry = None
        if args.otlp:
            telemetry = Telemetry(args.otlp)
            stack.callback(telemetry.close)
        server = stack.enter_context(serve(args.port)) if args.mode == "serve" else None
        previous = read_counters()
        time.sleep(0.25)
        announced = False
        while True:
            start = time.monotonic()
            values, previous = snapshot(args, previous)
            if server:
                server.values = values
                if not announced:
                    print(f"http://127.0.0.1:{server.server_port}/", flush=True)
                    announced = True
            else:
                print(json.dumps(values, separators=(",", ":")), flush=True)
            if telemetry:
                telemetry.emit(values)
            if args.mode == "monitor" and args.once:
                return
            time.sleep(max(0.25, args.interval - (time.monotonic() - start)))


def main():
    args = options()
    logging.disable()
    try:
        if args.mode == "export":
            asyncio.run(export(args))
        else:
            monitor(args)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # noqa: BLE001 - never expose paths, crawl data or plugin exception text
        print(f"spider_ops: {args.mode} failed ({type(exc).__name__})", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
