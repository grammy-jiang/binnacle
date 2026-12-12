"""Options of `binnacle serve`, kept out of the CLI module.

uvicorn imports ``binnacle.server`` itself (and again in each reload worker),
so the CLI cannot hand the server an argument: the ``--no-bearer-auth``
opt-in travels as the ``auth.bearer_auth`` setting's environment variable.
"""

import os
from typing import Annotated, TypedDict

import cyclopts

from binnacle.config import get_settings


class NativeReloadKwargs(TypedDict, total=False):
    """Extra ``uvicorn.run`` arguments for the Darwin checkout autoreload."""

    reload_dirs: list[str]


#: Hosts ``serve --no-bearer-auth`` may bind.
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})
#: Settings variable that ``serve --no-bearer-auth`` sets for the server module.
NO_BEARER_AUTH_ENV = "BINNACLE_AUTH__BEARER_AUTH"

#: The ``serve`` parameter: a bare ``--no-bearer-auth`` flag, never negated.
NoBearerAuth = Annotated[
    bool,
    cyclopts.Parameter(
        negative=(),
        help=(
            "Explicit opt-in: serve /mcp WITHOUT the bearer token. Use only "
            "for a loopback-only server whose sole route in is another "
            "authenticating layer, such as a Cloudflare Tunnel behind "
            "Cloudflare Access. Every request that reaches the listener gets "
            "full tool authority."
        ),
    ),
]


def apply_bearer_auth(host: str, *, disabled: bool) -> None:
    """Turn bearer auth off for this process tree when asked; loopback only."""
    if not disabled:
        return
    if host not in LOOPBACK_HOSTS:
        raise SystemExit(f"--no-bearer-auth needs a loopback --host, not {host!r}")
    os.environ[NO_BEARER_AUTH_ENV] = "false"
    get_settings.cache_clear()
