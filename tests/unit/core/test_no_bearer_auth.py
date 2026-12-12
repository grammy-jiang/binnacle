"""`binnacle serve --no-bearer-auth`: an explicit, loopback-only opt-out."""

import asyncio
from pathlib import Path
from types import SimpleNamespace

import httpx2
import pytest
from fastmcp.server.auth import StaticTokenVerifier

from binnacle import application, cli, config, serve_options, server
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


def _settings(tmp_path: Path) -> config.Settings:
    settings = config.Settings(
        roots=config.RootsSettings(default_root=tmp_path, extra_roots=()),
    )
    settings.jobs.socket_path = tmp_path / "manager.sock"
    settings.jobs.owner = "embedded"
    return settings


def _initialize_status(mcp) -> int:
    app = mcp.http_app()

    async def go():
        async with app.router.lifespan_context(app):
            transport = httpx2.ASGITransport(app=app)
            async with httpx2.AsyncClient(
                transport=transport, base_url="http://test"
            ) as client:
                r = await client.post("/mcp", json=INITIALIZE, headers=HEADERS)
                return r.status_code

    return asyncio.run(go())


def test_bearer_auth_defaults_on():
    assert config.AuthSettings().bearer_auth is True


def test_token_none_builds_a_server_without_a_verifier(tmp_path):
    mcp = application.create_application(
        settings=_settings(tmp_path), token=None, backend=MemoryCommands("j")
    )
    assert mcp.auth is None
    assert _initialize_status(mcp) == 200


def test_a_token_still_builds_the_static_verifier(tmp_path):
    mcp = application.create_application(
        settings=_settings(tmp_path), token="t", backend=MemoryCommands("j")
    )
    assert isinstance(mcp.auth, StaticTokenVerifier)
    assert _initialize_status(mcp) == 401


def test_disabled_setting_skips_the_token_file(monkeypatch, caplog):
    def no_read():
        raise AssertionError("the token file must not be read")

    monkeypatch.setattr(server, "_load_token", no_read)
    settings = SimpleNamespace(auth=SimpleNamespace(bearer_auth=False))
    with caplog.at_level("WARNING", logger=server.logger.name):
        assert server._bearer_token(settings) is None
    assert "event=bearer_auth state=disabled" in caplog.text


@pytest.mark.parametrize(
    "settings",
    [
        SimpleNamespace(auth=SimpleNamespace(bearer_auth=True)),
        SimpleNamespace(),  # restricted test settings without an auth section
    ],
)
def test_enabled_or_absent_setting_loads_the_token(monkeypatch, settings):
    monkeypatch.setattr(server, "_load_token", lambda: "loaded")
    assert server._bearer_token(settings) == "loaded"


def test_serve_refuses_no_bearer_auth_on_a_non_loopback_host(monkeypatch):
    import uvicorn

    monkeypatch.delenv(serve_options.NO_BEARER_AUTH_ENV, raising=False)
    monkeypatch.setattr(
        uvicorn, "run", lambda *a, **k: pytest.fail("must not start the server")
    )
    with pytest.raises(SystemExit, match="loopback"):
        cli.serve(host="0.0.0.0", port=8000, no_bearer_auth=True)
    assert serve_options.NO_BEARER_AUTH_ENV not in __import__("os").environ


@pytest.mark.parametrize("host", ["127.0.0.1", "::1", "localhost"])
def test_serve_no_bearer_auth_sets_the_setting_for_the_server(monkeypatch, host):
    import os

    import uvicorn

    started = []
    monkeypatch.delenv(serve_options.NO_BEARER_AUTH_ENV, raising=False)
    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: started.append(k["host"]))
    try:
        cli.serve(host=host, port=8000, no_bearer_auth=True)
        assert started == [host]
        assert os.environ[serve_options.NO_BEARER_AUTH_ENV] == "false"
        assert config.get_settings().auth.bearer_auth is False
    finally:
        monkeypatch.delenv(serve_options.NO_BEARER_AUTH_ENV, raising=False)
        config.get_settings.cache_clear()


def test_serve_default_leaves_bearer_auth_on(monkeypatch):
    import os

    import uvicorn

    monkeypatch.delenv(serve_options.NO_BEARER_AUTH_ENV, raising=False)
    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: None)
    cli.serve(host="127.0.0.1", port=8000)
    assert serve_options.NO_BEARER_AUTH_ENV not in os.environ
