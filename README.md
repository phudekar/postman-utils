# postman-utils

[![CI](https://github.com/phudekar/postman-utils/actions/workflows/ci.yml/badge.svg)](https://github.com/phudekar/postman-utils/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/postman-utils?cacheSeconds=3600)](https://pypi.org/project/postman-utils/)
[![Python](https://img.shields.io/pypi/pyversions/postman-utils?cacheSeconds=3600)](https://pypi.org/project/postman-utils/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/phudekar/postman-utils/blob/main/LICENSE)

Terminal utilities for the [Postman API](https://learning.postman.com/docs/developer/postman-api/intro-api/).
Each utility is a sub-command of `postman-utils`:

| Tool                        | What it does                                                             |
|-----------------------------|--------------------------------------------------------------------------|
| [`backup`](#backup)         | Browse your collections and back them up selectively as Postman v2.1 JSON |

## Install

```sh
uv tool install postman-utils     # or: pipx install postman-utils
postman-utils --help
```

## Setup

```sh
cp .env.example .env        # then paste your key from https://go.postman.co/settings/me/api-keys
```

| Variable             | Purpose                                   | Default     |
|----------------------|-------------------------------------------|-------------|
| `POSTMAN_API_KEY`    | Postman API key (required)                | —           |
| `POSTMAN_BACKUP_DIR` | Where backups are written                 | `./backups` |
| `POSTMAN_WORKSPACE`  | Limit to one workspace id                 | all         |
| `POSTMAN_API_BASE_URL` | Alternative API host (proxies, testing) | `https://api.getpostman.com` |

## backup

An interactive terminal app (built with [Textual](https://textual.textualize.io/)) that lists your
collections with when each was **last updated in Postman** and **last backed up**, flags each as
`missing`, `outdated` or `up to date`, and lets you back up exactly the ones you pick.

![Interactive backup](https://raw.githubusercontent.com/phudekar/postman-utils/main/docs/demo/interactive.gif)

```sh
postman-utils backup                       # interactive UI
postman-utils backup --backup-dir ~/pm     # flags override POSTMAN_BACKUP_DIR / POSTMAN_WORKSPACE
```

### Keys

| Key        | Action                                                        |
|------------|---------------------------------------------------------------|
| `↑/↓`      | Move                                                          |
| `space` / `enter` / click | Toggle selection                               |
| `a`        | Select / deselect all visible                                 |
| `b`        | Back up selected (or the highlighted row if none selected)    |
| `m`        | Back up all **missing** collections (respects the filter)     |
| `s`        | Back up all **missing + outdated** collections                |
| `/`        | Filter by name (`Esc`/`Enter` returns to the table)           |
| click header | Sort by that column (click again to reverse)               |
| `r`        | Refresh from Postman                                          |
| `ctrl+p`   | Command palette                                               |
| `q`        | Quit                                                          |

### Scripting / cron

![Backup from the command line](https://raw.githubusercontent.com/phudekar/postman-utils/main/docs/demo/cli.gif)

```sh
postman-utils backup list            # table of collections + backup status
postman-utils backup list --json     # same, machine-readable
postman-utils backup sync --dry-run  # what would be backed up
postman-utils backup sync            # back up missing collections
postman-utils backup sync --include-outdated   # also refresh stale backups
```

`sync` exits non-zero if any backup fails.

### Backup layout

```
backups/
  manifest.json                 # uid → file, backed_up_at, Postman updatedAt at backup time
  billing-api--12345-abcd.json  # <name-slug>--<collection uid>.json, importable into Postman
```

A collection is **outdated** when its `updatedAt` in Postman is newer than the one recorded at backup.
Files are overwritten in place, so to keep history, make the backup folder a git repo and commit after each sync.
Backup files dropped into the folder without a manifest entry are still recognised by the uid in their name.

## Keep your secrets out of git

Exported collections frequently contain tokens, passwords and API keys (auth settings, headers, variables).
`backups/` and `.env` are git-ignored here. If you keep backups in their own repository, make sure it is
private, and consider running [gitleaks](https://github.com/gitleaks/gitleaks) on it.

## Development

```sh
uv sync                      # create .venv with dev dependencies
uvx pre-commit install       # gitleaks + ruff on every commit
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

New tools live in their own sub-package under `src/postman_utils/` (see `backup/`) and expose
`register(subparsers)`, which adds the sub-command, and `run(args, client)`. Add the module to `TOOLS` in
`src/postman_utils/cli.py`; the shared `PostmanClient` and `.env` handling come for free.

Every push and pull request runs a gitleaks scan of the full git history, lint, and tests on Linux
(Python 3.11–3.14), macOS and Windows.

Setting `POSTMAN_API_BASE_URL` points the app at a different API host. The demo GIFs use this with a local
fake server and are recorded with [VHS](https://github.com/charmbracelet/vhs):

```sh
vhs docs/demo/interactive.tape && vhs docs/demo/cli.tape
```

## Releasing

Releases are published to PyPI from CI with [trusted publishing](https://docs.pypi.org/trusted-publishers/),
so no API token is stored in GitHub.

```sh
uv version --bump minor            # or patch / major
git commit -am "Release v$(uv version --short)"
git tag "v$(uv version --short)" && git push --follow-tags
```

The tag must match the version in `pyproject.toml`. After the checks pass, CI builds the package, publishes
it to PyPI and creates a GitHub release with generated notes.

## License

[MIT](https://github.com/phudekar/postman-utils/blob/main/LICENSE)
