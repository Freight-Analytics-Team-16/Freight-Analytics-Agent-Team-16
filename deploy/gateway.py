"""Authenticated hosting adapter; the existing review server stays on loopback.

One shared team workspace, not a multi-tenant service. TLS terminates at the host.
This module has no dependency on the parser or private datasets.
"""
from __future__ import annotations

import base64
import binascii
import hmac
import http.client
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

MAX_BODY = 50_000_000


def make_server(port: int, backend_port: int, origin: str, username: str, password: str):
    url = urlsplit(origin)
    if url.scheme != "https" or not url.netloc or url.path not in ("", "/") or url.query or url.fragment or url.username:
        raise ValueError("FL_PUBLIC_ORIGIN must be an HTTPS origin, without a path")
    if not username or ":" in username or len(password) < 16:
        raise ValueError("Set FL_WEB_USER and FL_WEB_PASSWORD (at least 16 characters)")
    expected = (username + ":" + password).encode("utf-8")
    public_origin = origin.rstrip("/")

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # no paths, credentials or customer data in access logs

        def reply(self, status, body=b"", headers=None):
            self.send_response(status)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for key, value in (headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self.forward()

        def do_POST(self):
            self.forward()

        def forward(self):
            # Health reveals no workspace state; check the real backend, not just this proxy.
            if self.command == "GET" and self.path == "/healthz":
                conn = http.client.HTTPConnection("127.0.0.1", backend_port, timeout=3)
                try:
                    conn.request("GET", "/", headers={"Host": f"127.0.0.1:{backend_port}"})
                    response = conn.getresponse()
                    self.reply(200 if response.status == 200 else 503, b"ready" if response.status == 200 else b"unavailable")
                except (OSError, http.client.HTTPException):
                    self.reply(503, b"unavailable")
                finally:
                    conn.close()
                return
            if self.headers.get("Host", "").lower() != url.netloc.lower():
                self.reply(403)
                return
            try:
                scheme, token = self.headers.get("Authorization", "").split(" ", 1)
                supplied = base64.b64decode(token, validate=True) if scheme.lower() == "basic" else b""
            except (ValueError, binascii.Error):
                supplied = b""
            if not hmac.compare_digest(supplied, expected):
                self.reply(401, headers={"WWW-Authenticate": 'Basic realm="Freight team workspace", charset="UTF-8"'})
                return
            # Browser credentials must not make cross-site requests usable for writes.
            request_origin = self.headers.get("Origin")
            if (request_origin and request_origin != public_origin) or self.headers.get("Sec-Fetch-Site") == "cross-site":
                self.reply(403)
                return
            if not self.path.startswith("/") or self.path.startswith("//") or self.headers.get("Transfer-Encoding"):
                self.reply(400)
                return
            lengths = self.headers.get_all("Content-Length", [])
            try:
                size = int(lengths[0]) if lengths else 0
            except ValueError:
                self.reply(400)
                return
            if len(lengths) > 1 or size < 0:
                self.reply(400)
                return
            if size > MAX_BODY:
                self.reply(413)
                return
            self.connection.settimeout(30)
            try:
                body = self.rfile.read(size)
            except OSError:
                self.reply(408)
                return
            if len(body) != size:
                self.reply(400)
                return
            conn = http.client.HTTPConnection("127.0.0.1", backend_port, timeout=900)
            try:
                headers = {"Host": f"127.0.0.1:{backend_port}", "Content-Length": str(size)}
                if self.headers.get("Content-Type"):
                    headers["Content-Type"] = self.headers["Content-Type"]
                conn.request(self.command, self.path, body=body, headers=headers)
                response = conn.getresponse()
                content = response.read()
                allowed = {"content-type", "content-disposition", "content-security-policy", "referrer-policy"}
                self.reply(response.status, content, {k: v for k, v in response.getheaders() if k.lower() in allowed})
            except (OSError, http.client.HTTPException):
                self.reply(502, b"Application unavailable")
            finally:
                conn.close()

    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    server.daemon_threads = True
    return server
