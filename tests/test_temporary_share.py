"""Provider selection and URL parsing, without contacting a tunnel provider."""
import importlib.util
from pathlib import Path
import sys
import socket

import pytest
from test_review_app import run_db  # noqa: F401 — synthetic database fixture


@pytest.fixture
def sharing(monkeypatch):
    folder = Path(__file__).resolve().parents[1] / "deploy"
    monkeypatch.syspath_prepend(str(folder))
    spec = importlib.util.spec_from_file_location("temporary_sharing", folder / "temporary.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("address", ["https://test123.lhr.life", "https://test123.app.lhr.life", "https://test123.lhr.rocks", "https://test123.localhost.run"])
def test_free_provider_address(sharing, address):
    log = 'Help: https://admin.localhost.run\n{"address":"' + address + '"}'
    assert sharing.extract_url(log, "localhost-run") == address


def test_failure_does_not_mistake_documentation_for_public_link(sharing):
    assert sharing.extract_url("help: https://admin.localhost.run; connection refused", "localhost-run") is None


def test_ssh_provider_is_isolated_and_targets_only_gateway(sharing, tmp_path):
    cmd = sharing.tunnel_command("localhost-run", tmp_path / "unused", tmp_path, 18766)
    assert "nokey@localhost.run" in cmd
    assert "80:127.0.0.1:18766" in cmd
    assert "IdentityAgent=none" in cmd
    assert "PubkeyAuthentication=no" in cmd
    assert cmd[1:3] == ["-F", "/dev/null"]
    assert "StrictHostKeyChecking=accept-new" in cmd


@pytest.mark.parametrize("address", ["https://test.ngrok-free.app", "https://test.ngrok-free.dev", "https://test.ngrok.dev"])
def test_ngrok_address(sharing, address):
    assert sharing.extract_url('{"msg":"started tunnel","url":"' + address + '"}', "ngrok") == address


def test_ngrok_disables_request_inspection(sharing, tmp_path):
    cmd = sharing.tunnel_command("ngrok", tmp_path / "unused", tmp_path, 18766)
    assert "--inspect=false" in cmd
    assert "http://127.0.0.1:18766" in cmd
    assert str(tmp_path / "ngrok.yml") in cmd


def test_offline_launcher_starts_requested_run_and_reuses_it(sharing, run_db):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    process = sharing.ensure_backend(port, run_db)
    try:
        assert process is not None and process.poll() is None
        meta = sharing.backend_meta(port)
        assert meta["run_id"] == "run-t29" and meta.get("workspace") is None
        assert sharing.ensure_backend(port, run_db) is None
    finally:
        process.terminate()
        process.wait(timeout=10)


@pytest.mark.parametrize("meta", [{"run_id": None, "workspace": {}}, {"run_id": "another-run", "workspace": None}])
def test_offline_launcher_refuses_wrong_mode_or_run(sharing, run_db, monkeypatch, meta):
    monkeypatch.setattr(sharing, "backend_meta", lambda port: meta)
    with pytest.raises(SystemExit, match="Stop the old sharing/app terminal"):
        sharing.ensure_backend(8767, run_db)


def test_offline_launcher_refuses_missing_database(sharing, tmp_path):
    with pytest.raises(SystemExit, match="Demo database not found"):
        sharing.ensure_backend(8767, tmp_path / "missing.sqlite")
