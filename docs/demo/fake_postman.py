"""Tiny stand-in for the Postman API, used to record the README demo GIFs without a real account.

    python docs/demo/fake_postman.py --port 5555 --seed /tmp/postman-utils-demo

--seed pre-populates a backup folder so the demo shows a mix of up to date, outdated and missing collections.
"""

from __future__ import annotations

import argparse
import json
import shutil
import time
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from postman_utils.backup.store import slugify

NOW = datetime.now(UTC).replace(microsecond=0)

# name, days since last update in Postman, seeded backup state
COLLECTIONS = [
    ("Accounts Service", 2, "current"),
    ("Auth / OAuth2 Flows", 0.1, "outdated"),
    ("Billing API", 9, "current"),
    ("Checkout v2", 1, "missing"),
    ("Inventory Sync", 30, "current"),
    ("Notifications Webhooks", 4, "outdated"),
    ("Partner Gateway", 0.5, "missing"),
    ("Payments - Stripe Sandbox", 6, "missing"),
    ("Search & Recommendations", 60, "current"),
    ("User Profile", 14, "missing"),
]


def iso(dt: datetime) -> str:
    return dt.isoformat().replace("+00:00", "Z")


def catalogue() -> list[dict]:
    out = []
    for i, (name, days, _) in enumerate(COLLECTIONS):
        cid = f"{i:08x}-demo-4c1a-9f00-{i:012x}"
        out.append(
            {
                "id": cid,
                "uid": f"1234567-{cid}",
                "name": name,
                "owner": "1234567",
                "createdAt": iso(NOW - timedelta(days=400 - i * 20)),
                "updatedAt": iso(NOW - timedelta(days=days)),
            }
        )
    return out


def export(info: dict) -> dict:
    return {
        "info": {
            "_postman_id": info["id"],
            "name": info["name"],
            "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
        },
        "item": [{"name": "Health check", "request": {"method": "GET", "url": "{{baseUrl}}/health"}}],
    }


def seed(root: Path) -> None:
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True)
    manifest = {}
    for info, (*_, state) in zip(catalogue(), COLLECTIONS, strict=True):
        if state == "missing":
            continue
        updated = datetime.fromisoformat(info["updatedAt"].replace("Z", "+00:00"))
        source = updated if state == "current" else updated - timedelta(days=3)
        filename = f"{slugify(info['name'])}--{info['uid']}.json"
        (root / filename).write_text(json.dumps(export(info), indent=2))
        manifest[info["uid"]] = {
            "name": info["name"],
            "file": filename,
            "backed_up_at": (source + timedelta(hours=5)).isoformat(),
            "source_updated_at": source.isoformat(),
        }
    (root / "manifest.json").write_text(json.dumps({"collections": manifest}, indent=2))


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/me":
            return self._json({"user": {"id": 1234567, "username": "demo-user"}})
        if self.path.startswith("/collections") and self.path.count("/") == 1:
            time.sleep(0.6)
            return self._json({"collections": catalogue()})
        uid = self.path.rsplit("/", 1)[-1]
        for info in catalogue():
            if info["uid"] == uid:
                time.sleep(0.35)
                return self._json({"collection": export(info)})
        self._json({"error": {"name": "notFound", "message": "Collection not found"}}, status=404)

    def _json(self, body: dict, status: int = 200) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args: object) -> None:
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=5555)
    parser.add_argument("--seed", type=Path)
    args = parser.parse_args()
    if args.seed:
        seed(args.seed)
    ThreadingHTTPServer(("127.0.0.1", args.port), Handler).serve_forever()
