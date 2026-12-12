"""`binnacle serve --no-bearer-auth`: an explicit, loopback-only opt-out."""

import asyncio
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import httpx2
import pytest
import uvicorn
from fastmcp.server.auth import StaticTokenVerifier

from binnacle import application, bearer_auth, cli, config, server
from binnacle.diagnostics import doctor_connectivity
from tests.command_support import MemoryCommands

INITIALIZE = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": "2025-06-18",
        "capabilities": {},
        "clientInfo": {"name": "no-bearer-test", "version": "0"},
    },
}
HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
}
MARKER = bearer_auth.MARKER_ENV


@pytest.fixture(autouse=True)
def no_marker(monkeypatch):
    """Start without the marker and never leak one that serve set."""
    monkeypatch.setenv(MARKER, "sentinel")
    monkeypatch.delenv(MARKER)
    yield
    os.environ.pop(MARKER, None)
    config.get_settings.cache_clear()


def _settings(tmp_path: Path) -> config.Settings:
    settings = config.Settings(
        roots=config.RootsSettings(default_root=tmp_path, extra_roots=()),
    )
    settings.jobs.socket_path = tmp_path / "manager.sock"
    settings.jobs.owner = "embedded"
    return settings


def _server(tmp_path, token):
    return application.create_application(
        settings=_settings(tmp_path), token=token, backend=MemoryCommands("j")
    )


def _status(mcp, headers=None) -> int:
    app = mcp.http_app(**server._transport_guard(mcp))

    async def go():
        async with app.router.lifespan_context(app):
            transport = httpx2.ASGITransport(app=app)
            async with httpx2.AsyncClient(
                transport=transport, base_url="http://127.0.0.1:8000"
            ) as client:
                r = await client.post(
                    "/mcp", json=INITIALIZE, headers={**HEADERS, **(headers or {})}
                )
                return r.status_code

    return asyncio.run(go())


# -- the application ---------------------------------------------------------


def test_token_none_builds_a_server_without_a_verifier(tmp_path):
    mcp = _server(tmp_path, None)
    assert mcp.auth is None
    assert _status(mcp) == 200


def test_a_token_still_builds_the_static_verifier(tmp_path):
    mcp = _server(tmp_path, "t")
    assert isinstance(mcp.auth, StaticTokenVerifier)
    assert server._transport_guard(mcp) == {}
    assert _status(mcp) == 401


@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        ({"Host": "127.0.0.1:8000"}, 200),
        ({"Host": "localhost:8000"}, 200),
        ({"Host": "evil.example"}, 421),
        ({"Host": "macbook-mcp.jiang.is"}, 421),
        ({"Origin": "https://evil.example"}, 403),
        ({"Origin": "https://claude.ai"}, 200),
        ({"Origin": "http://127.0.0.1:8000"}, 200),
    ],
)
def test_tokenless_server_refuses_foreign_host_and_origin(tmp_path, headers, expected):
    assert _status(_server(tmp_path, None), headers) == expected


def test_fastmcp_settings_cannot_widen_the_host_list(tmp_path, monkeypatch):
    import fastmcp

    monkeypatch.setattr(fastmcp.settings, "http_allowed_hosts", ["*"], raising=False)
    monkeypatch.setenv("FASTMCP_HTTP_ALLOWED_HOSTS", '["*"]')
    assert _status(_server(tmp_path, None), {"Host": "evil.example"}) == 421


# -- the server module: only the serve marker turns the token off ------------


def test_no_marker_loads_the_token(monkeypatch):
    monkeypatch.setattr(server, "_load_token", lambda: "loaded")
    assert server._bearer_token() == "loaded"


@pytest.mark.parametrize("host", ["127.0.0.1", "::1", "localhost", "127.0.0.2"])
def test_loopback_marker_skips_the_token_file(monkeypatch, caplog, host):
    def no_read():
        raise AssertionError("the token file must not be read")

    monkeypatch.setattr(server, "_load_token", no_read)
    monkeypatch.setenv(MARKER, f"{os.getpid()}:{host}")
    with caplog.at_level("WARNING", logger=server.logger.name):
        assert server._bearer_token() is None
    assert "event=bearer_auth state=disabled" in caplog.text
    assert MARKER not in os.environ  # children the server starts never see it


def test_reload_worker_accepts_its_reloaders_marker(monkeypatch):
    monkeypatch.setenv(MARKER, f"{os.getppid()}:127.0.0.1")
    assert bearer_auth.disabled_by_serve() is True


@pytest.mark.parametrize(
    "marker",
    [
        f"{os.getpid()}:0.0.0.0",
        f"{os.getpid()}:::",
        f"{os.getpid()}:",
        f"{os.getpid()}:example.com",
        "127.0.0.1",  # no process id
        "1:127.0.0.1",  # set by another process: inherited, not handed over
        "",
    ],
)
def test_foreign_or_non_loopback_marker_fails_closed(monkeypatch, marker):
    monkeypatch.setattr(server, "_load_token", lambda: "loaded")
    monkeypatch.setenv(MARKER, marker)
    with pytest.raises(RuntimeError, match="refusing"):
        server._bearer_token()


def test_settings_cannot_turn_the_token_off(monkeypatch, tmp_path):
    toml = tmp_path / "config.toml"
    toml.write_text("[auth]\nbearer_auth = false\n")
    monkeypatch.setenv("BINNACLE_CONFIG_FILE", str(toml))
    monkeypatch.setenv("BINNACLE_AUTH__BEARER_AUTH", "false")
    config.get_settings.cache_clear()
    assert not hasattr(config.get_settings().auth, "bearer_auth")
    monkeypatch.setattr(server, "_load_token", lambda: "loaded")
    assert server._bearer_token() == "loaded"


# -- binnacle serve ----------------------------------------------------------


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "192.168.1.5", "mac.local"])
def test_serve_refuses_no_bearer_auth_on_a_non_loopback_host(monkeypatch, host):
    monkeypatch.setattr(
        uvicorn, "run", lambda *a, **k: pytest.fail("must not start the server")
    )
    with pytest.raises(SystemExit, match="loopback"):
        cli.serve(host=host, port=8000, no_bearer_auth=True)
    assert MARKER not in os.environ


@pytest.mark.parametrize("host", ["127.0.0.1", "::1", "localhost"])
def test_serve_no_bearer_auth_hands_the_host_to_the_server(monkeypatch, host):
    seen = []
    monkeypatch.setattr(
        uvicorn, "run", lambda *a, **k: seen.append((k["host"], os.environ[MARKER]))
    )
    cli.serve(host=host, port=8000, no_bearer_auth=True)
    assert seen == [(host, f"{os.getpid()}:{host}")]
    assert bearer_auth.disabled_by_serve() is True


def test_serve_default_clears_a_stale_marker(monkeypatch):
    monkeypatch.setenv(MARKER, "127.0.0.1")
    seen = []
    monkeypatch.setattr(
        uvicorn, "run", lambda *a, **k: seen.append(os.environ.get(MARKER))
    )
    cli.serve(host="127.0.0.1", port=8000)
    assert seen == [None]
    assert bearer_auth.disabled_by_serve() is False


# -- binnacle doctor ---------------------------------------------------------


class _Tokenless(BaseHTTPRequestHandler):
    guard = True

    def do_POST(self):  # http.server API name
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        host = self.headers.get("Host", "").rsplit(":", 1)[0]
        self.send_response(421 if self.guard and host != "127.0.0.1" else 200)
        self.end_headers()

    def log_message(self, format, *args):  # silence
        pass


@pytest.fixture()
def tokenless_url():
    srv = HTTPServer(("127.0.0.1", 0), _Tokenless)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    _Tokenless.guard = True
    yield f"http://127.0.0.1:{srv.server_address[1]}/mcp"
    srv.shutdown()


def test_doctor_warns_on_a_guarded_tokenless_server(tokenless_url, tmp_path):
    checks = doctor_connectivity.check_endpoint(tokenless_url, tmp_path / "absent")
    assert [c.status for c in checks] == ["warn"]
    assert "--no-bearer-auth" in checks[0].detail


def test_doctor_fails_an_unguarded_tokenless_server(tokenless_url, tmp_path):
    _Tokenless.guard = False
    checks = doctor_connectivity.check_endpoint(tokenless_url, tmp_path / "absent")
    assert [c.status for c in checks] == ["fail"]
    assert "WITHOUT a token" in checks[0].detail
