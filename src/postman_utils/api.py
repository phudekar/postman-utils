"""Thin client for the parts of the Postman API we need."""

from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import httpx

DEFAULT_BASE_URL = "https://api.getpostman.com"
MAX_RETRIES = 5


class PostmanError(Exception):
    pass


@dataclass(frozen=True)
class CollectionInfo:
    id: str
    uid: str
    name: str
    owner: str
    created_at: datetime
    updated_at: datetime


def parse_timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class PostmanClient:
    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = DEFAULT_BASE_URL,
        timeout: float = 30.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._client = httpx.Client(
            base_url=base_url,
            headers={"X-Api-Key": api_key, "Accept": "application/json"},
            timeout=timeout,
            transport=transport,
        )

    def __enter__(self) -> PostmanClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def _get(self, path: str, params: dict[str, str] | None = None) -> dict[str, Any]:
        for attempt in range(MAX_RETRIES):
            try:
                response = self._client.get(path, params=params)
            except httpx.HTTPError as exc:
                raise PostmanError(f"Network error talking to Postman: {exc}") from exc

            if response.status_code == 429:
                wait = response.headers.get("Retry-After") or response.headers.get("RateLimit-Reset")
                time.sleep(min(float(wait) if wait else 2**attempt, 60))
                continue
            if response.status_code == 401:
                raise PostmanError("Postman rejected the API key (401). Check POSTMAN_API_KEY.")
            if response.is_error:
                raise PostmanError(f"Postman API {response.status_code} on {path}: {_error_message(response)}")
            return response.json()
        raise PostmanError(f"Still rate limited by Postman after {MAX_RETRIES} attempts on {path}")

    def whoami(self) -> str:
        user = self._get("/me").get("user", {})
        return user.get("username") or user.get("fullName") or str(user.get("id", "unknown"))

    def list_collections(self, workspace: str | None = None) -> list[CollectionInfo]:
        params = {"workspace": workspace} if workspace else None
        seen: dict[str, CollectionInfo] = {}
        for raw in self._get("/collections", params).get("collections", []):
            info = CollectionInfo(
                id=raw["id"],
                uid=raw["uid"],
                name=raw.get("name") or raw["uid"],
                owner=str(raw.get("owner", "")),
                created_at=parse_timestamp(raw["createdAt"]),
                updated_at=parse_timestamp(raw["updatedAt"]),
            )
            seen.setdefault(info.uid, info)
        return sorted(seen.values(), key=lambda c: c.name.lower())

    def export_collection(self, uid: str) -> dict[str, Any]:
        """Return the collection in Postman v2.1 format, ready to re-import."""
        return self._get(f"/collections/{uid}")["collection"]


def _error_message(response: httpx.Response) -> str:
    try:
        error = response.json().get("error", {})
        return error.get("message") or error.get("name") or response.text
    except ValueError:
        return response.text[:200]
