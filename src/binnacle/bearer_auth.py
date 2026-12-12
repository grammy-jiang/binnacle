"""The ``serve --no-bearer-auth`` hand-off from the CLI to the server module.

uvicorn imports ``binnacle.server`` itself (and again in each reload worker),
so ``binnacle serve`` cannot pass the server an argument. It hands the opt-out
over in a private environment marker that holds its own process id and the
host it binds. Nothing else turns bearer auth off: no setting, config key or
other variable does. The server takes the marker out of its environment, so
no process it starts inherits it, and accepts it only from its own process
or its parent (a reload worker's reloader); anything else fails closed.
"""

import ipaddress
import os

#: Private marker that only ``binnacle serve --no-bearer-auth`` sets.
MARKER_ENV = "BINNACLE_SERVE_NO_BEARER_AUTH_HOST"
#: Browser origins, besides the server's own, that may call a server running
#: without bearer auth. Claude's connector calls from Anthropic's servers and
#: is not expected to send one; it is listed so a stray claude.ai Origin can
#: never lock that connector out. No CORS is served, so a claude.ai page still
#: cannot send the JSON POST an MCP call needs, and Host checks stay strict.
ALLOWED_ORIGINS = ("https://claude.ai",)


def is_loopback(host: str) -> bool:
    """True for ``localhost`` and any loopback IP literal."""
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return False


def hand_over(host: str, *, disabled: bool) -> None:
    """Set the marker for ``serve --no-bearer-auth``; clear any stale one."""
    os.environ.pop(MARKER_ENV, None)
    if not disabled:
        return
    if not is_loopback(host):
        raise SystemExit(f"--no-bearer-auth needs a loopback --host, not {host!r}")
    os.environ[MARKER_ENV] = f"{os.getpid()}:{host}"


def disabled_by_serve() -> bool:
    """True when ``serve --no-bearer-auth`` handed the opt-out over.

    Takes the marker out of the environment. A marker that another process
    set, or that names anything but a loopback host, fails closed: the server
    refuses to start rather than serve without the token.
    """
    marker = os.environ.pop(MARKER_ENV, None)
    if marker is None:
        return False
    pid, _, host = marker.partition(":")
    if pid not in (str(os.getpid()), str(os.getppid())) or not is_loopback(host):
        raise RuntimeError(
            f"{MARKER_ENV} was not set by this server's own `binnacle serve "
            "--no-bearer-auth` on a loopback host; refusing to serve without "
            "bearer auth"
        )
    return True
