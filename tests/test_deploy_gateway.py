"""Hosting boundary tests; no model calls or customer data."""
import base64
import http.client
import importlib.util
from pathlib import Path
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

spec = importlib.util.spec_from_file_location("deploy_gateway", Path(__file__).resolve().parents[1] / "deploy/gateway.py")
gateway = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gateway)
ORIGIN = "https://freight.example"
PASSWORD = "synthetic-test-password"


@pytest.fixture
def service():
    seen = []

    class Backend(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            seen.append(dict(self.headers))
            body = b"synthetic xlsx bytes"
            self.send_response(200)
            self.send_header("Content-Disposition", 'attachment; filename="test.xlsx"')
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            self.do_GET()

    backend = ThreadingHTTPServer(("127.0.0.1", 0), Backend)
    public = gateway.make_server(0, backend.server_port, ORIGIN, "team", PASSWORD)
    for server in (backend, public):
        threading.Thread(target=server.serve_forever, daemon=True).start()

    def request(method="GET", headers=None, body=None):
        default = {"Host": "freight.example", "Authorization": "Basic " + base64.b64encode(f"team:{PASSWORD}".encode()).decode()}
        default.update(headers or {})
        conn = http.client.HTTPConnection("127.0.0.1", public.server_port, timeout=5)
        conn.request(method, "/", body=body, headers=default)
        response = conn.getresponse()
        result = response.status, dict(response.getheaders()), response.read()
        conn.close()
        return result

    yield request, seen, backend.server_port, public.server_port
    for server in (public, backend):
        server.shutdown()
        server.server_close()


@pytest.mark.parametrize("authorization", ["", "Bearer nope", "Basic !!!", "Basic d3Jvbmc6cGFzc3dvcmQ="])
def test_missing_or_wrong_auth_never_reaches_backend(service, authorization):
    request, seen, _, _ = service
    assert request(headers={"Authorization": authorization})[0] == 401
    assert not seen


def test_authorized_download_and_host_rewrite(service):
    request, seen, port, _ = service
    status, headers, body = request()
    assert status == 200
    assert body == b"synthetic xlsx bytes"
    assert headers["Content-Disposition"].endswith('"test.xlsx"')
    assert seen[0]["Host"] == f"127.0.0.1:{port}"
    assert "Authorization" not in seen[0]


@pytest.mark.parametrize("headers", [{"Host": "evil.example"}, {"Origin": "https://evil.example"}, {"Sec-Fetch-Site": "cross-site"}])
def test_cross_site_request_is_blocked(service, headers):
    request, seen, _, _ = service
    assert request("POST", headers=headers, body=b"{}")[0] == 403
    assert not seen


def test_same_origin_post_is_forwarded(service):
    request, seen, _, _ = service
    assert request("POST", headers={"Origin": ORIGIN}, body=b"{}")[0] == 200
    assert len(seen) == 1


def test_oversized_upload_rejected_before_backend(service):
    request, seen, _, _ = service
    assert request("POST", headers={"Content-Length": "50000001"})[0] == 413
    assert not seen


def test_health_checks_backend_without_credentials(service):
    _, seen, _, port = service
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request("GET", "/healthz")
    response = conn.getresponse()
    assert (response.status, response.read()) == (200, b"ready")
    assert len(seen) == 1
    conn.close()


def test_insecure_configuration_is_refused():
    with pytest.raises(ValueError):
        gateway.make_server(0, 8766, "http://freight.example", "team", PASSWORD)
    with pytest.raises(ValueError):
        gateway.make_server(0, 8766, ORIGIN, "team", "short")
