"""`postman-utils` entry point. Each tool registers its own sub-command (see TOOLS)."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from rich.console import Console

from . import __version__
from .api import DEFAULT_BASE_URL, PostmanClient, PostmanError
from .backup import commands as backup

TOOLS = [backup]

err_console = Console(stderr=True)

API_KEY_HELP = (
    "Set POSTMAN_API_KEY (environment or a .env file in the current directory).\n"
    "Create a key at https://go.postman.co/settings/me/api-keys"
)


def load_dotenv(path: Path = Path(".env")) -> None:
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.removeprefix("export ").partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="postman-utils", description="Utilities for working with the Postman API.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(title="tools", metavar="TOOL")
    for tool in TOOLS:
        tool.register(sub)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not hasattr(args, "run"):
        parser.print_help()
        return 0

    load_dotenv()
    api_key = os.environ.get("POSTMAN_API_KEY")
    if not api_key:
        err_console.print(f"[bold red]No Postman API key found.[/]\n{API_KEY_HELP}")
        return 2

    base_url = os.environ.get("POSTMAN_API_BASE_URL", DEFAULT_BASE_URL)
    with PostmanClient(api_key, base_url=base_url) as client:
        try:
            return args.run(args, client)
        except PostmanError as exc:
            err_console.print(f"[bold red]{exc}[/]")
            return 1


def entrypoint() -> None:
    raise SystemExit(main())
