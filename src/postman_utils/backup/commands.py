"""`postman-utils backup …`: interactive browser plus `list` and `sync` for scripts and cron."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from rich.console import Console
from rich.progress import BarColumn, MofNCompleteColumn, Progress, SpinnerColumn, TextColumn
from rich.table import Table

from ..api import PostmanClient, PostmanError
from ..fmt import when
from .store import BackupStore, Status, status_text

console = Console()


def register(tools: argparse._SubParsersAction) -> None:
    # SUPPRESS so options work both before and after the sub-command without the subparser clobbering them.
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--backup-dir",
        type=Path,
        default=argparse.SUPPRESS,
        help="where backups are written (default: $POSTMAN_BACKUP_DIR or ./backups)",
    )
    common.add_argument("--workspace", default=argparse.SUPPRESS, help="only show collections from this workspace id")

    parser = tools.add_parser(
        "backup",
        parents=[common],
        help="browse collections and back them up selectively",
        description="Browse Postman collections and back them up selectively. Opens the interactive UI by default.",
    )
    parser.set_defaults(run=run, command="ui")
    sub = parser.add_subparsers(dest="command", metavar="COMMAND")
    sub.add_parser("ui", parents=[common], help="interactive browser (default)")
    list_cmd = sub.add_parser("list", parents=[common], help="print collections with backup status")
    list_cmd.add_argument("--json", action="store_true", help="machine-readable output")
    sync_cmd = sub.add_parser("sync", parents=[common], help="back up missing collections non-interactively")
    sync_cmd.add_argument("--include-outdated", action="store_true", help="also refresh backups older than Postman")
    sync_cmd.add_argument("--dry-run", action="store_true", help="show what would be backed up")


def run(args: argparse.Namespace, client: PostmanClient) -> int:
    backup_dir = getattr(args, "backup_dir", None) or Path(os.environ.get("POSTMAN_BACKUP_DIR", "backups"))
    store = BackupStore(backup_dir.expanduser().resolve())
    workspace = getattr(args, "workspace", None) or os.environ.get("POSTMAN_WORKSPACE")

    match args.command:
        case "list":
            return cmd_list(client, store, workspace, as_json=args.json)
        case "sync":
            return cmd_sync(client, store, workspace, args.include_outdated, args.dry_run)
        case _:
            from .tui import BackupApp

            BackupApp(client, store, workspace).run()
            return 0


def cmd_list(client: PostmanClient, store: BackupStore, workspace: str | None, *, as_json: bool) -> int:
    with console.status("Fetching collections…"):
        collections = client.list_collections(workspace)

    if as_json:
        rows = []
        for info in collections:
            record = store.record_for(info.uid)
            rows.append(
                {
                    "uid": info.uid,
                    "name": info.name,
                    "updated_at": info.updated_at.isoformat(),
                    "backed_up_at": record.backed_up_at.isoformat() if record else None,
                    "backup_file": str(store.root / record.file) if record else None,
                    "status": store.status(info).value,
                }
            )
        print(json.dumps(rows, indent=2))
        return 0

    table = Table(title=f"Postman collections  →  {store.root}", title_justify="left")
    table.add_column("Collection", style="bold", min_width=20)
    table.add_column("Updated in Postman", no_wrap=True)
    table.add_column("Backed up", no_wrap=True)
    table.add_column("Status", no_wrap=True)
    for info in collections:
        record = store.record_for(info.uid)
        table.add_row(
            info.name,
            when(info.updated_at, sep="\n"),
            when(record.backed_up_at if record else None, sep="\n"),
            status_text(store.status(info)),
        )
    console.print(table)
    return 0


def cmd_sync(
    client: PostmanClient, store: BackupStore, workspace: str | None, include_outdated: bool, dry_run: bool
) -> int:
    with console.status("Fetching collections…"):
        collections = client.list_collections(workspace)

    wanted = {Status.MISSING, Status.OUTDATED} if include_outdated else {Status.MISSING}
    targets = [info for info in collections if store.status(info) in wanted]
    if not targets:
        console.print(f"[green]✓ Nothing to back up[/] ({len(collections)} collections checked)")
        return 0
    if dry_run:
        for info in targets:
            console.print(status_text(store.status(info)), info.name)
        console.print(f"[dim]Dry run: {len(targets)} collection(s) would be backed up to {store.root}[/]")
        return 0

    failures = 0
    columns = (SpinnerColumn(), TextColumn("{task.description}"), BarColumn(), MofNCompleteColumn())
    with Progress(*columns, console=console, transient=True) as progress:
        task = progress.add_task("Backing up", total=len(targets))
        for info in targets:
            progress.update(task, description=info.name)
            try:
                record = store.save(info, client.export_collection(info.uid))
                progress.console.print(f"[green]✓[/] {info.name}  [dim]→ {record.file}[/]")
            except (PostmanError, OSError) as exc:
                failures += 1
                progress.console.print(f"[red]✗[/] {info.name}: {exc}")
            progress.advance(task)

    console.print(f"Backed up {len(targets) - failures}/{len(targets)} to {store.root}")
    return 1 if failures else 0
