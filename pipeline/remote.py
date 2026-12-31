"""Authenticated coordinator for trusted workers on loopback or an SSH tunnel."""

import hmac
from http.client import HTTPConnection, IncompleteRead
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
import re
import secrets
import sqlite3

from .plan import decode, encode, integer, MAX_BODY


def authorization():
    token = os.getenv("SPIDER_PIPELINE_TOKEN", "")
    if not re.fullmatch("[!-~]{32,256}", token):
        raise ValueError("set SPIDER_PIPELINE_TOKEN to a random token of 32 to 256 visible ASCII characters")
    return "Bearer " + token


class Handler(BaseHTTPRequestHandler):
    timeout = 15

    def log_message(self, *args):
        pass

    def do_POST(self):
        auth = self.headers.get("Authorization", "")
        if not auth.isascii() or not hmac.compare_digest(auth, self.server.authorization):
            self.send_error(401)
            return
        if self.path not in ("/claim", "/retry-claim", "/renew", "/fail", "/finish"):
            self.send_error(404)
            return
        try:
            size = integer(int(self.headers.get("Content-Length", "0")), 1, MAX_BODY)
            body = self.rfile.read(size)
            if len(body) != size:
                raise ValueError("incomplete request")
            message = decode(body)
            result = self.server.queue.call(self.path[1:], message)
            response = encode(result)
        except (TypeError, KeyError, ValueError, OverflowError, RecursionError, sqlite3.ProgrammingError):
            self.send_error(400)
            return
        except sqlite3.Error:
            self.send_error(503)
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(response)))
        self.end_headers()
        self.wfile.write(response)


def serve(queue, port):
    auth = authorization()
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        server.queue = queue
        server.authorization = auth
        print(f"http://127.0.0.1:{server.server_port}", flush=True)
        server.serve_forever()


class Remote:
    def __init__(self, endpoint):
        match = re.fullmatch(r"http://127\.0\.0\.1:([0-9]{1,5})/?", endpoint)
        if not match:
            raise ValueError("use http://127.0.0.1:PORT with local SSH forwarding")
        self.port = integer(int(match[1]), 1, 65535)
        self.authorization = authorization()

    def call(self, action, message):
        if action == "claim":
            body = encode(dict(message, request_id=secrets.token_hex(16)))
            # Older coordinators ignore request_id. Use a distinct retry path
            # so they reject the retry instead of granting another lease.
            retry = "retry-claim"
        elif action in ("finish", "fail"):
            body = encode(dict(message, idempotent=True))
            retry = action
        else:
            return self.request(action, encode(message))
        try:
            return self.request(action, body)
        except (OSError, IncompleteRead):
            return self.request(retry, body)

    def request(self, action, body):
        conn = HTTPConnection("127.0.0.1", self.port, timeout=15)
        try:
            conn.request("POST", "/" + action, body=body,
                         headers={"Authorization": self.authorization, "Content-Type": "application/json"})
            response = conn.getresponse()
            if response.status != 200:
                raise ValueError(f"coordinator returned HTTP {response.status} for {action}")
            body = response.read(MAX_BODY + 1)
            if len(body) > MAX_BODY:
                raise ValueError("oversized coordinator response")
            if response.length:
                raise IncompleteRead(body, response.length)
            result = decode(body)
            if not isinstance(result, dict):
                raise ValueError("invalid coordinator response")
            return result
        finally:
            conn.close()
