"""Share a local freight app through a password-protected temporary tunnel.

No server subscription. Default: ngrok free plan (account and authtoken required).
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
import sqlite3
import subprocess
import sys
import threading
import time

from gateway import make_server


def tunnel_command(provider, binary, runtime, port):
    if provider == "ngrok":
        return [str(runtime / "tools/ngrok"), "http", f"http://127.0.0.1:{port}",
                "--config", str(runtime / "ngrok.yml"), "--log=stdout", "--log-format=json", "--inspect=false"]
    if provider == "cloudflare":
        return [str(binary), "tunnel", "--no-autoupdate", "--protocol", "http2", "--url", f"http://127.0.0.1:{port}"]
    # Isolate this task from personal SSH config, private keys and SSH agents.
    return ["ssh", "-F", "/dev/null", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15",
            "-o", "StrictHostKeyChecking=accept-new", "-o", f"UserKnownHostsFile={runtime / 'ssh_known_hosts'}",
            "-o", "IdentityAgent=none", "-o", "PubkeyAuthentication=no", "-o", "PasswordAuthentication=no",
            "-o", "KbdInteractiveAuthentication=no", "-o", "ExitOnForwardFailure=yes",
            "-o", "ServerAliveInterval=30", "-o", "ServerAliveCountMax=3",
            "-R", f"80:127.0.0.1:{port}", "nokey@localhost.run", "--", "--output", "json"]


def extract_url(text, provider):
    if provider == "ngrok":
        suffix = r"(?:ngrok-free\.app|ngrok-free\.dev|ngrok\.app|ngrok\.dev|ngrok\.io)"
    else:
        suffix = r"trycloudflare\.com" if provider == "cloudflare" else r"(?:lhr\.life|lhr\.rocks|localhost\.run)"
    for match in re.finditer(r"https://([a-z0-9-]+(?:\.[a-z0-9-]+)*)\." + suffix + r"\b", text):
        if match.group(1) not in ("admin", "docs", "www"):
            return match.group()
    return None


def backend_meta(port):
    """Probe the local freight backend before publishing it; no credentials or client rows are returned."""
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        connection.request("GET", "/api/meta")
        response = connection.getresponse()
        if response.status != 200 or not response.getheader("Server", "").startswith("freight-review-app"):
            raise SystemExit("This port is not a healthy freight app; refusing to share it")
        return json.loads(response.read())
    finally:
        connection.close()


def ensure_backend(port, database=None):
    """Reuse the requested run or start and own it until sharing ends. Never silently replace a demo with import mode."""
    expected = None
    if database is not None:
        database = Path(database).resolve()
        if not database.is_file():
            raise SystemExit(f"Demo database not found: {database}")
        with sqlite3.connect(f"{database.as_uri()}?mode=ro", uri=True) as con:
            ids = [r[0] for r in con.execute("SELECT run_id FROM pipeline_run")]
        if len(ids) != 1:
            raise SystemExit("Select a demo database containing exactly one run")
        expected = ids[0]
    owned = None
    try:
        try:
            meta = backend_meta(port)
        except ConnectionRefusedError:
            command = [sys.executable, "-m", "freight_lineitems.review_app", "--port", str(port)]
            if database is not None:
                command += ["--db", str(database)]
            owned = subprocess.Popen(command)
            deadline = time.monotonic() + 15
            while True:
                if owned.poll() is not None:
                    raise SystemExit("The app could not start; see the message above")
                try:
                    meta = backend_meta(port)
                    break
                except ConnectionRefusedError:
                    if time.monotonic() >= deadline:
                        raise SystemExit("The app did not become ready within 15 seconds")
                    time.sleep(.1)
        if expected is not None and (meta.get("run_id") != expected or meta.get("workspace") is not None):
            raise SystemExit("Another app mode/run is already using this port. Stop the old sharing/app terminal with Ctrl-C, then restart the offline launcher.")
        return owned
    except BaseException:
        if owned and owned.poll() is None:
            owned.terminate()
            owned.wait(timeout=10)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=("ngrok", "localhost-run", "cloudflare"), default="ngrok")
    parser.add_argument("--backend-port", type=int, default=8766)
    parser.add_argument("--port", type=int, default=18766)
    parser.add_argument("--db", type=Path, help="share one saved offline run; start it with the sharing process")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    runtime = root / "data/interim/local-preview"
    runtime.mkdir(parents=True, exist_ok=True)
    binary = runtime / "tools/cloudflared"
    if args.provider == "cloudflare" and not binary.exists():
        raise SystemExit("Install the official cloudflared executable at data/interim/local-preview/tools/cloudflared")
    if args.provider == "ngrok":
        if not (runtime / "tools/ngrok").exists():
            raise SystemExit("Install the official ngrok executable at data/interim/local-preview/tools/ngrok")
        config_path = runtime / "ngrok.yml"
        if not config_path.exists():
            import getpass
            import yaml
            print("Free ngrok account required: https://dashboard.ngrok.com/get-started/your-authtoken", flush=True)
            token = getpass.getpass("Paste your ngrok authtoken here (hidden), then press Enter: ").strip()
            if not token:
                raise SystemExit("No token entered; nothing was shared")
            fd = os.open(config_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as stream:
                yaml.safe_dump({"version": "3", "agent": {"authtoken": token}}, stream)
    owned_app = ensure_backend(args.backend_port, args.db)
    password = secrets.token_urlsafe(18)
    log_path = runtime / "tunnel.log"
    log = log_path.open("w")
    print(f"Connecting to {args.provider}; waiting for a temporary URL (up to 45 seconds)...", flush=True)
    command = tunnel_command(args.provider, binary, runtime, args.port)
    child = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT)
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
            match = extract_url(log_path.read_text(), args.provider)
            if match:
                break
            time.sleep(.25)
        if not match:
            detail = log_path.read_text()[-1800:]
            raise SystemExit("Temporary link could not be created. Connection details:\n" + detail)
        origin = match
        server = make_server(args.port, args.backend_port, origin, "team16", password)
        state = runtime / "temporary-share.json"
        fd = os.open(state, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as output:
            json.dump({"url": origin, "username": "team16", "password": password, "pid": os.getpid(),
                       "tunnel_pid": child.pid, "backend_port": args.backend_port, "provider": args.provider}, output, indent=2)
        print(f"Temporary URL: {origin}\nUsername: team16\nPassword: {password}\nKeep this terminal open. Stop with Ctrl-C.", flush=True)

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
