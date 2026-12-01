"""Task 40b: the review server answers while a browser holds an unused connection open.

Before task 40b the server read one connection at a time. A browser connects ahead of use; while such a connection
stayed silent, no other request was answered (measured on commit bec14f3 and on 6855ff6: no answer for as long as
the connection was open). Every link and button of the page then looked dead for tens of seconds. No browser is
needed here: plain sockets and urllib on the synthetic run database."""

import json
import socket
import threading
import time
import urllib.request

import pytest

import ui_synth
from freight_lineitems import review_app as RA
from freight_lineitems.review_app import App, ReviewServer


@pytest.fixture(scope="module")
def served(tmp_path_factory):
    d = tmp_path_factory.mktemp("t40b")
    app = App(ui_synth.build(d / "run.sqlite"), d / "review.sqlite", "tester")
    srv = ReviewServer(app, 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv, f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()
    app.store.close()


def _get(base, path, timeout=3):
    t = time.perf_counter()
    with urllib.request.urlopen(base + path, timeout=timeout) as r:
        body = json.loads(r.read())
    return body, time.perf_counter() - t


def test_a_silent_connection_does_not_hold_up_the_others(served):
    srv, base = served
    idle = [socket.create_connection(("127.0.0.1", srv.server_address[1])) for _ in range(6)]   # as many as a browser opens
    try:
        time.sleep(0.1)
        for path in ("/api/meta", "/api/table/shipments?limit=50", "/api/table/claims?limit=50", "/api/review"):
            _, s = _get(base, path)
            assert s < 1.0, f"{path} took {s:.2f} s with idle connections open"
    finally:
        for c in idle:
            c.close()


def test_a_half_sent_request_does_not_hold_up_the_others(served):
    srv, base = served
    slow = socket.create_connection(("127.0.0.1", srv.server_address[1]))
    try:
        slow.sendall(b"POST /api/review/start HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\n"
                     b"Content-Length: 40\r\n\r\n{")                 # the body never arrives
        time.sleep(0.1)
        body, s = _get(base, "/api/review")
        assert s < 1.0 and body["started"] is False                 # answered, and the half request started nothing
    finally:
        slow.close()


def test_a_silent_connection_is_dropped_after_the_idle_time(served, monkeypatch):
    srv, _ = served
    monkeypatch.setattr(RA._Handler, "timeout", 0.3)
    c = socket.create_connection(("127.0.0.1", srv.server_address[1]))
    c.settimeout(3)
    try:
        assert c.recv(1) == b""                                      # the server closed it; nothing was sent
    finally:
        c.close()
    assert RA.IDLE_SECONDS <= 30


def test_requests_at_the_same_time_are_all_answered_and_work_one_at_a_time(served, monkeypatch):
    """Twelve requests at once: every one gets its answer, and no two are inside the application at the same time
    (the run data and the review file are not safe for two requests at once)."""
    srv, base = served
    inside, most, lock = [0], [0], threading.Lock()
    real = RA.V.table

    def watched(*a, **kw):
        with lock:
            inside[0] += 1
            most[0] = max(most[0], inside[0])
        try:
            time.sleep(0.02)
            return real(*a, **kw)
        finally:
            with lock:
                inside[0] -= 1
    monkeypatch.setattr(RA.V, "table", watched)
    got, errs = [], []

    def one(k):
        try:
            got.append(_get(base, f"/api/table/{('shipments', 'claims', 'carriers')[k % 3]}?limit=50", timeout=10)[0]["total"])
        except Exception as e:  # noqa: BLE001
            errs.append(repr(e))
    ts = [threading.Thread(target=one, args=(k,)) for k in range(12)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errs and len(got) == 12 and most[0] == 1


def test_the_full_size_synthetic_run_has_the_size_of_the_development_split(tmp_path):
    from freight_lineitems.review_data import RunData, open_run_db
    con = open_run_db(ui_synth.build(tmp_path / "full.sqlite", full_size=True))
    data = RunData(con)
    con.close()
    assert (len(data.claims), len(data.shipments)) == (908, 813)
    assert sum(bool(s.stored.get("suggestions")) for s in data.shipments.values()) >= 90
