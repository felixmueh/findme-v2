# AGENTS.md

Felix's engineering preferences live in the home repo, `../AGENTS.md`. Instructions in this file override them when they conflict.

## Orientation

Before any repository work, read:

- `~/.config/findme-v2/ENVIRONMENT.md` for the active environment

If `~/.config/findme-v2/ENVIRONMENT.md` does not exist, ask the user which environment this is before continuing. Do not create `.agent/ENVIRONMENT.md`, `.agents/ENVIRONMENT.md`, or any other active environment marker inside the repository.

The active environment file must live outside the repo and should be a symlink to one of:

- `docs/environments/laptop.md`
- `docs/environments/server.md`
- `docs/environments/laptop-sbx.md`
- `docs/environments/server-sbx.md`

Example:

```bash
mkdir -p ~/.config/findme-v2
ln -sf "$PWD/docs/environments/server.md" ~/.config/findme-v2/ENVIRONMENT.md
```

Before design or implementation work, also read:

- `docs/DESIGN.md` for current product and system decisions

Keep product decisions in `docs/DESIGN.md`, not in this file. This file is for durable instructions to future agents.

## Engineering Style

This is personal-use software for a known environment. Prefer small, direct, maintainable solutions over broad abstractions or generic configurability.

Prioritize:

- small code
- maintainable design
- high interaction speed
- explicit server-side configuration
- strong tests for core behavior
- clear error messages
- direct solutions for the actual use case

Use the `tdd` skill for implementation work. Core behavior should be developed test-first through public interfaces.

When working on search behavior, ranking, indexing signals, domain vocabulary, or search evaluation, run the local DND search benchmark/evaluation command before considering the work complete. The benchmark is allowed to depend on the local DND source mount and does not need to run in generic CI.

For search/profile performance work, keep the main path numeric and simple rather than preserving old object paths or compatibility layers. See `docs/SEARCH.md` and `SEARCH_PROFILES_DESIGN.md` for the detailed hot-path and profile-runtime decisions.

## Environments

This project is used from exactly four environments:

- laptop host
- server host
- laptop Docker sandbox
- server Docker sandbox

The host and sandbox may share the same repository working directory. The active environment marker must not live inside the repository.

Committed environment descriptions live in `docs/environments/`. Each profile describes accessible paths, writable paths, safe commands, commands that require explicit confirmation, and how to serve and index the app.

Each worktree has its own app port recorded in the repository-root `.port` file. When launching the app, use the port from `.port` for that worktree, including Docker sandbox port publishing, except on the server host environment. The server host must always serve on port 8000 regardless of `.port`.

When reporting a user-facing app URL, use the LAN address form `http://<server-address>:<port>` with the active app port, rather than `localhost`.

Use `config/findme.dev.toml` on laptop and laptop-sbx. This indexes only `sample-assets` and may share `.findme-data` between the laptop host and laptop sandbox.

Use `config/findme.server.local.toml` on server and server-sbx. It is git-ignored and exists only on the server; `config/findme.example.toml` shows the format. Both server environments may assume `/media/NAS/main/Documents/DND` is mounted. The production Docker deployment stores its host data under `/media/ssd/databases/findme-v2` and mounts it at `/var/lib/findme-v2` inside the container.

Treat `/media/ssd/databases/findme-v2` as the main production index on the host, and `/var/lib/findme-v2` as its container path. Do not assume the sandbox has a disposable copy of the index; avoid destructive cleanup or long rebuilds unless the user explicitly confirms that this environment should mutate the shared index.

Install development tools or dependencies in the sandbox when they are needed to build, test, or evaluate the project. Keep production deployment assumptions documented in `docs/DESIGN.md` or `docs/STACK.md` rather than inferring them from the sandbox.

## No Generic Fallbacks

Do not add fallback mechanisms just to support unknown environments.

If the configured environment is missing a required tool, directory, or dependency, fail clearly with an actionable error. Do not silently degrade into a weaker generic path unless the user explicitly asks for that behavior.

## Source Safety

Asset source directories are read-only inputs. Do not write index files, metadata, generated derivatives, or cache data into source directories.

The complete DND asset library is mounted read-only at:

```text
/media/NAS/main/Documents/DND
```

Prefer the local development sample library at:

```text
sample-assets
```

Use the sample library for normal development and tests. If more realistic coverage is needed, copy only the required assets from the read-only DND mount into `sample-assets`, keep the sample set below 40 GB, and do not bulk-mirror the full library.

## Compatibility

Do not preserve backwards compatibility by default. This is personal-use software in a controlled environment; when an API, data shape, CLI contract, or frontend contract should change, update callers and tests directly instead of adding compatibility layers. Add temporary compatibility only when the user explicitly asks for a migration bridge.

## Scope Discipline

Do not expand v1 scope without an explicit user decision. When a design decision changes, update `docs/DESIGN.md` so future work starts from the same understanding.

## Work Tracking

Agents may keep local todo trackers in `trackers/*.md` when useful for multi-step work.

Commit completed, coherent work whenever it is sensible to do so.
