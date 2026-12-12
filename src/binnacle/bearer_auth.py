"""The ``serve --no-bearer-auth`` hand-off from the CLI to the server module.

uvicorn imports ``binnacle.server`` itself (and again in each reload worker),
so ``binnacle serve`` cannot pass the server an argument. It hands the opt-out
over in a private environment marker that holds the host it binds. Nothing
else turns bearer auth off: no setting, config key or other variable does,
and the server re-checks that the marker names a loopback host, refusing to
start when it does not.
"""

import ipaddress
import os

#: Private marker that only ``binnacle serve --no-bearer-auth`` sets.
MARKER_ENV = "BINNACLE_SERVE_NO_BEARER_AUTH_HOST"
#: Browser origins, besides the server's own, that may call a server running
#: without bearer auth. Host checks stay strict either way.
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
    os.environ[MARKER_ENV] = host


def disabled_by_serve() -> bool:
    """True when ``serve --no-bearer-auth`` handed the opt-out over.

    A marker that names anything but a loopback host fails closed: the
    server refuses to start rather than serve without the token.
    """
    host = os.environ.get(MARKER_ENV)
    if host is None:
        return False
    if not is_loopback(host):
        raise RuntimeError(
            f"{MARKER_ENV} does not name a loopback host; refusing to serve "
            "without bearer auth"
        )
    return True
