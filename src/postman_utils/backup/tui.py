"""Interactive Textual app: browse collections, filter, multi-select and back up."""

from __future__ import annotations

from datetime import UTC, datetime

from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, DataTable, Footer, Header, Input, ProgressBar, Static
from textual.widgets.data_table import CellDoesNotExist, RowDoesNotExist

from ..api import CollectionInfo, PostmanClient, PostmanError
from ..fmt import when
from .store import BackupRecord, BackupStore, Status, compute_status, status_text

COLUMNS = (
    ("sel", " "),
    ("name", "Collection"),
    ("updated", "Updated in Postman"),
    ("backed", "Backed up"),
    ("status", "Status"),
)
STATUS_ORDER = {Status.MISSING: 0, Status.OUTDATED: 1, Status.CURRENT: 2}
EPOCH = datetime.min.replace(tzinfo=UTC)


class ConfirmScreen(ModalScreen[bool]):
    BINDINGS = [Binding("y", "answer(True)", "Yes"), Binding("n,escape", "answer(False)", "No")]

    def __init__(self, message: str) -> None:
        super().__init__()
        self.message = message

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Static(self.message)
            with Horizontal():
                yield Button("Back up (y)", variant="primary", id="yes")
                yield Button("Cancel (n)", id="no")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "yes")

    def action_answer(self, answer: bool) -> None:
        self.dismiss(answer)


class BackupApp(App[None]):
    TITLE = "Postman Backup"
    AUTO_FOCUS = "DataTable"
    CSS = """
    #filter { margin: 0 1; }
    DataTable { height: 1fr; }
    #progress { height: 1; padding: 0 1; display: none; }
    #summary { height: 1; padding: 0 1; background: $panel; }
    ConfirmScreen { align: center middle; }
    #dialog { width: 64; height: auto; border: thick $primary; background: $surface; padding: 1 2; }
    #dialog Horizontal { height: auto; align: right middle; margin-top: 1; }
    #dialog Button { margin-left: 1; }
    """
    BINDINGS = [
        Binding("space", "toggle_select", "Select"),
        Binding("a", "toggle_all", "Select all"),
        Binding("b", "backup_selected", "Back up"),
        Binding("m", "backup_missing", "Back up missing"),
        Binding("s", "sync", "Sync all"),
        Binding("r", "refresh", "Refresh"),
        Binding("slash", "focus_filter", "Filter"),
        Binding("escape", "focus_table", "Table", show=False),
        Binding("q", "quit", "Quit"),
    ]

    def __init__(self, client: PostmanClient, store: BackupStore, workspace: str | None = None) -> None:
        super().__init__()
        self.client = client
        self.store = store
        self.workspace = workspace
        self.collections: dict[str, CollectionInfo] = {}
        self.selected: set[str] = set()
        self.filter_text = ""
        self.sort_column = "name"
        self.sort_reverse = False
        self.busy = False
        self._refocus_table = True

    def compose(self) -> ComposeResult:
        yield Header()
        yield Input(placeholder="Filter collections…  (press / to focus, Esc to return)", id="filter")
        yield DataTable(cursor_type="row", zebra_stripes=True)
        yield ProgressBar(id="progress", show_eta=False)
        yield Static("Loading…", id="summary")
        yield Footer()

    def on_mount(self) -> None:
        self.sub_title = str(self.store.root)
        table = self.query_one(DataTable)
        for key, label in COLUMNS:
            table.add_column(label, key=key)
        self.action_refresh()

    # ---------------------------------------------------------------- loading

    def action_refresh(self) -> None:
        if self.busy:
            self.notify("Wait for the running backup to finish", severity="warning")
            return
        self._refocus_table = not isinstance(self.focused, Input)
        self.query_one(DataTable).loading = True
        self.load_collections()

    @work(thread=True, exclusive=True, group="load")
    def load_collections(self) -> None:
        try:
            user = self.client.whoami()
            collections = self.client.list_collections(self.workspace)
        except PostmanError as exc:
            self.call_from_thread(self._load_failed, str(exc))
            return
        self.call_from_thread(self._loaded, user, collections)

    def _loaded(self, user: str, collections: list[CollectionInfo]) -> None:
        self.store.reload()
        self.collections = {c.uid: c for c in collections}
        self.selected &= self.collections.keys()
        self.sub_title = f"{user}  ·  {self.store.root}"
        table = self.query_one(DataTable)
        table.loading = False
        self.rebuild_table()
        if self._refocus_table:
            # The loading overlay steals focus; hand it back unless the user was typing a filter.
            self.call_after_refresh(table.focus)

    def _load_failed(self, message: str) -> None:
        self.query_one(DataTable).loading = False
        self.query_one("#summary", Static).update(Text(message, style="bold red"))
        self.notify(message, title="Could not load collections", severity="error", timeout=10)

    # ---------------------------------------------------------------- table

    def _visible(self) -> list[tuple[CollectionInfo, BackupRecord | None, Status]]:
        needle = self.filter_text.lower()
        rows = []
        for info in self.collections.values():
            if needle in info.name.lower():
                record = self.store.record_for(info.uid)
                rows.append((info, record, compute_status(info, record)))
        sort_keys = {
            "name": lambda r: r[0].name.lower(),
            "updated": lambda r: r[0].updated_at,
            "backed": lambda r: r[1].backed_up_at if r[1] else EPOCH,
            "status": lambda r: (STATUS_ORDER[r[2]], r[0].name.lower()),
            "sel": lambda r: (r[0].uid not in self.selected, r[0].name.lower()),
        }
        rows.sort(key=sort_keys[self.sort_column], reverse=self.sort_reverse)
        return rows

    def _cells(self, info: CollectionInfo, record: BackupRecord | None, status: Status) -> list[Text | str]:
        mark = Text("✔", style="bold cyan") if info.uid in self.selected else Text("")
        backed_up = when(record.backed_up_at if record else None)
        return [mark, info.name, when(info.updated_at), backed_up, status_text(status)]

    def _cursor_uid(self) -> str | None:
        table = self.query_one(DataTable)
        if table.row_count == 0:
            return None
        return table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value

    def rebuild_table(self) -> None:
        table = self.query_one(DataTable)
        current = self._cursor_uid()
        table.clear()
        for info, record, status in self._visible():
            table.add_row(*self._cells(info, record, status), key=info.uid)
        if current:
            try:
                table.move_cursor(row=table.get_row_index(current))
            except RowDoesNotExist:
                pass
        self.update_summary()

    def refresh_row(self, uid: str) -> None:
        info = self.collections[uid]
        record = self.store.record_for(uid)
        table = self.query_one(DataTable)
        try:
            for (key, _), value in zip(COLUMNS, self._cells(info, record, compute_status(info, record)), strict=True):
                table.update_cell(uid, key, value)
        except CellDoesNotExist:
            pass  # row is filtered out

    def update_summary(self) -> None:
        counts = {s: 0 for s in Status}
        for info in self.collections.values():
            counts[self.store.status(info)] += 1
        summary = Text.assemble(
            (f"{len(self.collections)} collections", "bold"),
            "  ·  ",
            (f"{counts[Status.MISSING]} missing", "red"),
            "  ·  ",
            (f"{counts[Status.OUTDATED]} outdated", "yellow"),
            "  ·  ",
            (f"{counts[Status.CURRENT]} up to date", "green"),
            "  ·  ",
            (f"{len(self.selected)} selected", "cyan"),
        )
        if self.filter_text:
            summary.append(f"  ·  filter: {self.filter_text!r}", style="dim")
        self.query_one("#summary", Static).update(summary)

    def on_input_changed(self, event: Input.Changed) -> None:
        self.filter_text = event.value.strip()
        self.rebuild_table()

    def on_input_submitted(self, event: Input.Submitted) -> None:
        self.action_focus_table()

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        self._toggle(event.row_key.value)

    def on_data_table_header_selected(self, event: DataTable.HeaderSelected) -> None:
        column = event.column_key.value
        self.sort_reverse = not self.sort_reverse if column == self.sort_column else False
        self.sort_column = column
        self.rebuild_table()

    # ---------------------------------------------------------------- selection

    def _toggle(self, uid: str | None) -> None:
        if uid is None:
            return
        self.selected.symmetric_difference_update({uid})
        self.refresh_row(uid)
        self.update_summary()

    def action_toggle_select(self) -> None:
        self._toggle(self._cursor_uid())

    def action_toggle_all(self) -> None:
        visible = {info.uid for info, _, _ in self._visible()}
        if visible <= self.selected:
            self.selected -= visible
        else:
            self.selected |= visible
        self.rebuild_table()

    def action_focus_filter(self) -> None:
        self.query_one("#filter", Input).focus()

    def action_focus_table(self) -> None:
        self.query_one(DataTable).focus()

    # ---------------------------------------------------------------- backups

    def action_backup_selected(self) -> None:
        uids = sorted(self.selected, key=lambda u: self.collections[u].name.lower())
        if not uids and (current := self._cursor_uid()):
            uids = [current]
        self._confirm_and_backup(uids, "selected")

    def action_backup_missing(self) -> None:
        uids = [info.uid for info, _, status in self._visible() if status is Status.MISSING]
        self._confirm_and_backup(uids, "missing")

    def action_sync(self) -> None:
        uids = [info.uid for info, _, status in self._visible() if status is not Status.CURRENT]
        self._confirm_and_backup(uids, "missing or outdated")

    def _confirm_and_backup(self, uids: list[str], label: str) -> None:
        if self.busy:
            self.notify("A backup is already running", severity="warning")
            return
        if not uids:
            self.notify(f"No {label} collections to back up ✓")
            return
        if len(uids) == 1:
            self.run_backup(uids)
            return

        names = "\n".join(f"  • {self.collections[u].name}" for u in uids[:8])
        more = f"\n  … and {len(uids) - 8} more" if len(uids) > 8 else ""
        scope = " (matching the current filter)" if self.filter_text else ""
        message = f"Back up {len(uids)} {label} collections{scope} to\n{self.store.root}?\n\n{names}{more}"

        def on_answer(confirmed: bool | None) -> None:
            if confirmed:
                self.run_backup(uids)

        self.push_screen(ConfirmScreen(message), on_answer)

    @work(thread=True, exclusive=True, group="backup")
    def run_backup(self, uids: list[str]) -> None:
        self.call_from_thread(self._backup_started, len(uids))
        failures: list[tuple[str, str]] = []
        for uid in uids:
            info = self.collections[uid]
            try:
                self.store.save(info, self.client.export_collection(uid))
            except (PostmanError, OSError) as exc:
                failures.append((info.name, str(exc)))
            self.call_from_thread(self._backup_progress, uid)
        self.call_from_thread(self._backup_finished, len(uids), failures)

    def _backup_started(self, total: int) -> None:
        self.busy = True
        progress = self.query_one("#progress", ProgressBar)
        progress.update(total=total, progress=0)
        progress.display = True

    def _backup_progress(self, uid: str) -> None:
        self.query_one("#progress", ProgressBar).advance(1)
        self.selected.discard(uid)
        self.refresh_row(uid)
        self.update_summary()

    def _backup_finished(self, total: int, failures: list[tuple[str, str]]) -> None:
        self.busy = False
        self.query_one("#progress", ProgressBar).display = False
        self.rebuild_table()
        done = total - len(failures)
        if done:
            self.notify(f"Backed up {done} collection{'s' if done != 1 else ''}", title="Done")
        for name, error in failures:
            self.notify(error, title=f"Failed: {name}", severity="error", timeout=10)
