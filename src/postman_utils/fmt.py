from __future__ import annotations

from datetime import UTC, datetime

from rich.text import Text


def humanize(dt: datetime, now: datetime | None = None) -> str:
    seconds = int(((now or datetime.now(UTC)) - dt).total_seconds())
    if seconds < 60:
        return "just now"
    for unit, size in (("y", 31_536_000), ("mo", 2_592_000), ("d", 86_400), ("h", 3_600), ("m", 60)):
        if seconds >= size:
            return f"{seconds // size}{unit} ago"
    return "just now"


def when(dt: datetime | None, sep: str = "  ") -> Text:
    if dt is None:
        return Text("—", style="dim")
    return Text.assemble((dt.astimezone().strftime("%Y-%m-%d %H:%M"), ""), (f"{sep}{humanize(dt)}", "dim"))
