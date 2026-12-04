# Binnacle local agent guide

This file is the repository entry point for **Codex and other local agents that
honour `AGENTS.md`**. `DEVELOPMENT.md` is the canonical source for repository
development and deployment workflow. If this file and `DEVELOPMENT.md` ever
disagree, follow `DEVELOPMENT.md` and repair this file in the same change.

Claude Code uses `CLAUDE.md`; both agent entry points share the same canonical
development contract.

## Binnacle has moved to Rust

This checkout is the former Python implementation. Rust development happens in
`~/Projects/binnacle-rust-mcp` (maintained checkout `~/Projects/binnacle-rust-k2`
on `dev/k-generic`). A session started here does not load the Rust entry files.
For any Rust work, start the session in `~/Projects/binnacle-rust-k2`, or first
read its `CLAUDE.md`, `AGENTS.md` and `docs/development/OWNER-DECISIONS.md`, then:

- run `python3 scripts/devenv.py status` there before anything else;
- drive each task with `python3 scripts/devenv.py advance <ID>` (it runs the
  next stage and stops on anything but PASS) instead of chaining stages by hand;
- use `devenv.py remote-check` and `release-build` instead of hand-rolled
  `ssh`, `rsync` or `cargo` sessions on the build hosts.

## Before editing

- Run `uv run scripts/dev.py doctor` to validate the checkout.
- Run `uv run scripts/dev.py worktrees` before deciding where to work or what
  can be cleaned.
- Prefer `uv run scripts/dev.py worktree-create PATH --branch BRANCH --base
  master` for substantial or parallel work. Do not copy `.venv` between
  worktrees.
- This repository is developed by multiple agents concurrently. Re-read
  `git status`, relevant refs, and the worktree inventory immediately before
  commit, rebase, deploy, branch deletion, or cleanup.
- Never reset, stash, clean, overwrite, force-delete, or remove work belonging
  to another worktree/session. Preserve dirty, locked, unmerged, or unknown
  worktrees. Use `worktree-cleanup` dry-run first and `--apply` only after it
  reports the target safe.

## Development and quality gates

- Start with focused tests, then use the repository-managed test layers
  documented in `DEVELOPMENT.md` and `docs/testing.md`.
- Explicit repository gates are:
  - `uv run pre-commit run --all-files`
  - `uv run pre-commit run --hook-stage pre-push --all-files`
  - `uv run tox -e coverage-policy -- --seed 12345`
  - `uv run tox` when the full supported Python matrix is required.
- Do not replace `scripts/run_test_suite.py` with a direct `pytest -n` full
  suite; the ordinary-process lane is part of the test contract.
- Ruff, Bandit, uv-lock and other project-aware Python tools run from the
  locked project environment. Do not add a second pre-commit-managed version
  for them. Python tool/dependency updates belong to the `uv` ecosystem;
  pre-commit Dependabot updates are for hook-native repositories.
- If tests create a separate Git repository, do not let inherited repository
  local variables such as `GIT_DIR` or `GIT_WORK_TREE` point that Git command
  back at Binnacle.

## Stage 1 OS-independent design rules

The native FastMCP server still owns all MCP lifecycle, Provider,
Transform and Middleware responsibility. Portable Binnacle Core and
Linux platform implementations are separated by explicit ordinary
Python contracts. See `docs/os-independent-stage1-architecture.md`.
Never add a FeatureRegistry/Provider router, replace durable jobs with
FastMCP Tasks or infer macOS support from the new boundaries.

Process identity, native signals, cgroups, systemd provisioning,
service deployment and accepted parity require real independent
source-bound review; self-tests are not review approval. Preserve
Linux v1.0.1 MCP/RPC records, unit templates and the stable Job Manager
active-job restart gate. Run the OS6 inventory before integration.

## Deployment boundary

- Development completion is not deployment. Never substitute a direct push to
  `master` or `proof-of-concept` for the deployment gate.
- Deploy only with `.venv/bin/python scripts/deploy_smoke.py deploy TARGET`.
  The gate requires the reviewed CI result and a fast-forward target, waits for
  a quiet production window, performs the live smoke, and atomically updates
  `master` plus `proof-of-concept`.
- The production preflight requires a clean tracked tree. Untracked files are
  allowed only under `docs/`; untracked files elsewhere still block deploy.
- In dev mode, a `pyproject.toml` or `uv.lock` change is synchronized with
  `uv sync --locked --group dev` and the MCP service is restarted so the smoke
  exercises the new environment. Rollback re-synchronizes the old environment.
- The stable `binnacle-jobs.service` is **not** restarted by the deployment
  flow. Restarting it is a separate operation with its own quiet gate; do not
  restart it while durable jobs are active.
- After deployment or host changes, use the relevant doctors/smokes described
  in `DEVELOPMENT.md`, `docs/testing.md`, and `CLAUDE.md`.

## Canonical references

- Repository workflow: `DEVELOPMENT.md`
- Test semantics: `docs/testing.md`
- Quality gates: `docs/quality-gates.md`
- GitHub rulesets and dependency automation: `docs/github-governance.md`
- Version/provenance: `docs/versioning.md`
- Distribution readiness: `docs/release-readiness.md`
- Claude Code / host-specific operational detail: `CLAUDE.md`
