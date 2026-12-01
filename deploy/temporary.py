"""Share an already-running local app through a password-protected Quick Tunnel.

No server subscription or Cloudflare account. Stop this process to revoke the URL.
Runtime details and passwords are written only under git-ignored data/.
"""
from __future__ import annotations

import argparse
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import signal
import subprocess
import threading
import time

from gateway import make_server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend-port", type=int, default=8766)
    parser.add_argument("--port", type=int, default=18766)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    runtime = root / "data/interim/local-preview"
    runtime.mkdir(parents=True, exist_ok=True)
    binary = runtime / "tools/cloudflared"
    if not binary.exists():
        raise SystemExit("Install the official cloudflared executable at data/interim/local-preview/tools/cloudflared")
    owned_app = None
    connection = http.client.HTTPConnection("127.0.0.1", args.backend_port, timeout=5)
    try:
        connection.request("GET", "/")
        response = connection.getresponse()
        if response.status != 200 or not response.getheader("Server", "").startswith("freight-review-app"):
            raise SystemExit("This port is not a healthy freight app; refusing to share it")
        response.read()
    except ConnectionRefusedError:
        import sys
        owned_app = subprocess.Popen([sys.executable, "-m", "freight_lineitems.review_app", "--port", str(args.backend_port)])
    finally:
        connection.close()
    password = secrets.token_urlsafe(18)
    log_path = runtime / "tunnel.log"
    log = log_path.open("w")
    child = subprocess.Popen([str(binary), "tunnel", "--no-autoupdate", "--protocol", "http2", "--url",
                              f"http://127.0.0.1:{args.port}"], stdout=log, stderr=subprocess.STDOUT)
    server = None

    def stop(*_):
        child.terminate()
        if server:
            threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        deadline = time.monotonic() + 45
        match = None
        while child.poll() is None and time.monotonic() < deadline:
            match = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", log_path.read_text())
            if match:
                break
            time.sleep(.25)
        if not match:
            raise SystemExit("No temporary URL obtained; see data/interim/local-preview/tunnel.log")
        origin = match.group()
        server = make_server(args.port, args.backend_port, origin, "team16", password)
        state = runtime / "temporary-share.json"
        fd = os.open(state, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as output:
            json.dump({"url": origin, "username": "team16", "password": password, "pid": os.getpid(),
                       "tunnel_pid": child.pid, "backend_port": args.backend_port}, output, indent=2)
        print(f"Temporary URL: {origin}\nLogin details: {state}\nStop with Ctrl-C.", flush=True)

        def watch():
            child.wait()
            server.shutdown()

        threading.Thread(target=watch, daemon=True).start()
        server.serve_forever()
    finally:
        if server:
            server.server_close()
        if child.poll() is None:
            child.terminate()
        try:
            child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
        log.close()
        if owned_app and owned_app.poll() is None:
            owned_app.terminate()
            owned_app.wait(timeout=10)


if __name__ == "__main__":
    main()
