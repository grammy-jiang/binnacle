# `binnacle serve --no-bearer-auth`

An explicit opt-in that serves `/mcp` without the bearer token, matching
the Rust server's flag of the same name. It exists for a server whose only
route in from outside is an authenticating gateway, such as a Cloudflare
Tunnel behind Cloudflare Access, for clients (Claude's custom connectors)
that cannot send a static bearer token.

## What it does

- Only `binnacle serve --no-bearer-auth` turns the token off. No config key
  or `BINNACLE_*` variable does. `serve` hands the server a private marker
  (`BINNACLE_SERVE_NO_BEARER_AUTH_HOST`, holding its process id and host);
  the server removes it from its environment, so commands, jobs and tests
  it starts never inherit it, and accepts it only from its own process or
  its reloader. Anything else refuses to start.
- `--host` must be a loopback address (`127.0.0.1`, `::1`, `localhost`).
- Without the token the HTTP app refuses a foreign `Host` (421) and a
  foreign `Origin` (403) against DNS rebinding. cloudflared must send
  `originRequest.httpHostHeader: 127.0.0.1:8000`.
- `binnacle doctor` reports the endpoint as WARN (not FAIL) when it serves
  without a token and refuses a foreign Host, and FAIL when it does not.
- `binnacle mode dev|prod` on Darwin keeps a trailing `--no-bearer-auth`.

## What it costs

Every local process and user on the machine can call the server without
the token, the same as on the Pi's Rust server. The ChatGPT tunnel-client
keeps sending its token, which is then ignored. Keep the listener on
loopback and let cloudflared verify the Access token
(`originRequest.access` with `required: true`).
