import asyncio
import json
from datetime import UTC, datetime

import httpx
import pytest

from postman_utils.api import PostmanClient, PostmanError
from postman_utils.backup.store import BackupStore, Status
from postman_utils.backup.tui import BackupApp

COLLECTIONS = [
    {
        "id": "a1",
        "uid": "1-a1",
        "name": "Billing API",
        "owner": "1",
        "createdAt": "2026-01-01T00:00:00.000Z",
        "updatedAt": "2026-12-01T10:00:00.000Z",
    },
    {
        "id": "b2",
        "uid": "1-b2",
        "name": "Auth / Login",
        "owner": "1",
        "createdAt": "2026-01-01T00:00:00.000Z",
        "updatedAt": "2026-12-10T10:00:00.000Z",
    },
]


def fake_postman(request: httpx.Request) -> httpx.Response:
    if request.headers.get("X-Api-Key") != "good":
        return httpx.Response(401, json={"error": {"name": "AuthenticationError"}})
    if request.url.path == "/me":
        return httpx.Response(200, json={"user": {"id": 1, "username": "tester"}})
    if request.url.path == "/collections":
        return httpx.Response(200, json={"collections": COLLECTIONS})
    uid = request.url.path.rsplit("/", 1)[-1]
    name = next(c["name"] for c in COLLECTIONS if c["uid"] == uid)
    return httpx.Response(200, json={"collection": {"info": {"name": name}, "item": []}})


@pytest.fixture
def client():
    with PostmanClient("good", transport=httpx.MockTransport(fake_postman)) as c:
        yield c


def test_list_and_status_transitions(client, tmp_path):
    store = BackupStore(tmp_path)
    billing, auth = sorted(client.list_collections(), key=lambda c: c.name)[::-1]
    assert billing.name == "Billing API"
    assert store.status(billing) is Status.MISSING

    record = store.save(billing, client.export_collection(billing.uid))
    assert record.file == "billing-api--1-a1.json"
    assert json.loads((tmp_path / record.file).read_text())["info"]["name"] == "Billing API"
    assert BackupStore(tmp_path).status(billing) is Status.CURRENT  # survives reload via manifest

    newer = billing.__class__(**{**billing.__dict__, "updated_at": datetime(2026, 12, 15, tzinfo=UTC)})
    assert store.status(newer) is Status.OUTDATED


def test_rename_replaces_old_file(client, tmp_path):
    store = BackupStore(tmp_path)
    info = client.list_collections()[0]
    store.save(info, {"item": []})
    renamed = info.__class__(**{**info.__dict__, "name": "Renamed"})
    store.save(renamed, {"item": []})
    assert sorted(p.name for p in tmp_path.glob("*--*.json")) == [f"renamed--{info.uid}.json"]


def test_bad_key_gives_friendly_error():
    with PostmanClient("bad", transport=httpx.MockTransport(fake_postman)) as c:
        with pytest.raises(PostmanError, match="API key"):
            c.list_collections()


def test_tui_backs_up_missing(client, tmp_path):
    store = BackupStore(tmp_path)

    async def scenario():
        app = BackupApp(client, store)
        async with app.run_test(size=(140, 30)) as pilot:
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert app.query_one("DataTable").row_count == 2
            await pilot.press("m")  # back up missing -> confirm dialog
            await pilot.press("y")
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert all(store.status(c) is Status.CURRENT for c in app.collections.values())

            await pilot.press("slash", "b", "i", "l", "l", "enter")
            assert app.query_one("DataTable").row_count == 1

    asyncio.run(scenario())
    assert len(list(tmp_path.glob("*--*.json"))) == 2


def test_cli_dispatches_backup_subcommands(tmp_path, monkeypatch, capsys):
    from postman_utils import cli

    monkeypatch.chdir(tmp_path)  # keep a developer's real .env out of the test
    monkeypatch.setenv("POSTMAN_API_KEY", "good")
    monkeypatch.setattr(
        cli, "PostmanClient", lambda key, **_: PostmanClient(key, transport=httpx.MockTransport(fake_postman))
    )
    backups = str(tmp_path / "backups")

    assert cli.main(["backup", "sync", "--backup-dir", backups]) == 0
    capsys.readouterr()
    assert cli.main(["backup", "--backup-dir", backups, "list", "--json"]) == 0
    rows = json.loads(capsys.readouterr().out)
    assert {r["status"] for r in rows} == {"up to date"}


def test_cli_without_tool_prints_help(capsys):
    from postman_utils import cli

    assert cli.main([]) == 0
    assert "backup" in capsys.readouterr().out
