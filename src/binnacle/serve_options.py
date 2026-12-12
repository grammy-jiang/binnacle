"""Options of `binnacle serve`, kept out of the CLI module.

``--no-bearer-auth`` reaches the server through :mod:`binnacle.bearer_auth`.
"""

from typing import Annotated, TypedDict

import cyclopts

from binnacle.bearer_auth import hand_over as apply_bearer_auth

__all__ = ["NativeReloadKwargs", "NoBearerAuth", "apply_bearer_auth"]


class NativeReloadKwargs(TypedDict, total=False):
    """Extra ``uvicorn.run`` arguments for the Darwin checkout autoreload."""

    reload_dirs: list[str]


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
            "full tool authority; foreign Host and Origin headers are refused."
        ),
    ),
]
