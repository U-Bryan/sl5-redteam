"""SHA-256 disk-cached Tavily client with budget enforcement."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from tavily import TavilyClient

ROOT_DIR = Path(__file__).resolve().parents[2]
CACHE_DIR = ROOT_DIR / "raw_cache" / "tavily"
BUDGET_PATH = ROOT_DIR / "ops" / "budget.json"


class TavilyBudgetExceeded(RuntimeError):
    """Raised when Tavily usage would exceed the configured hard cap."""


def _canonical_key(op: str, payload: dict[str, Any]) -> str:
    raw = json.dumps({"op": op, "payload": payload}, sort_keys=True, ensure_ascii=True)
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return f"{op}_{digest[:24]}"


def _load_budget() -> dict[str, Any]:
    if not BUDGET_PATH.exists():
        return {}
    return json.loads(BUDGET_PATH.read_text(encoding="utf-8"))


def _record_usage(credits: int) -> None:
    if credits <= 0 or not BUDGET_PATH.exists():
        return
    data = json.loads(BUDGET_PATH.read_text(encoding="utf-8"))
    tavily_cfg = data.setdefault("platforms", {}).setdefault(
        "tavily", {"unit": "credits", "available": 50000, "hard_cap": 1500, "used": 0}
    )
    tavily_cfg["used"] = int(tavily_cfg.get("used", 0)) + int(credits)
    data["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    BUDGET_PATH.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _extract_credits(response: dict[str, Any], default_estimate: int = 1) -> int:
    usage = response.get("usage")
    if isinstance(usage, dict):
        for key in ("credits", "total_credits", "search_credits", "extract_credits"):
            if key in usage and isinstance(usage[key], (int, float)):
                return int(usage[key])
    return default_estimate


class CachedTavilyClient:
    """Thin wrapper around TavilyClient with SHA-256 disk caching and budget tracking."""

    def __init__(self, cache_dir: Path | None = None, api_key: str | None = None) -> None:
        self.cache_dir = cache_dir or CACHE_DIR
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._api_key = api_key
        self._client: TavilyClient | None = None

    def _get_client(self) -> TavilyClient:
        if self._client is None:
            key = self._api_key or os.environ.get("TAVILY_API_KEY", "")
            if not key:
                raise RuntimeError("TAVILY_API_KEY is not set in environment")
            self._client = TavilyClient(api_key=key)
        return self._client

    def _check_budget(self, estimated_credits: int = 1) -> None:
        budget = _load_budget()
        tavily_cfg = budget.get("platforms", {}).get("tavily", {})
        used = int(tavily_cfg.get("used", 0))
        cap = int(tavily_cfg.get("hard_cap", 1500))
        if used + estimated_credits > cap:
            raise TavilyBudgetExceeded(
                f"Tavily cap reached or exceeded: used={used}, est={estimated_credits}, cap={cap}"
            )

    def _cached_call(
        self,
        op: str,
        payload: dict[str, Any],
        fn: Any,
        estimated_credits: int = 1,
    ) -> dict[str, Any]:
        key = _canonical_key(op, payload)
        cache_file = self.cache_dir / f"{key}.json"
        if cache_file.exists():
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            cached["_cache_hit"] = True
            return cached

        self._check_budget(estimated_credits=estimated_credits)
        resp = fn()
        credits = _extract_credits(resp, default_estimate=estimated_credits)
        _record_usage(credits)
        envelope = {
            "op": op,
            "request": payload,
            "cached_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "credits_charged": credits,
            "response": resp,
        }
        cache_file.write_text(json.dumps(envelope, indent=2, ensure_ascii=False), encoding="utf-8")
        envelope["_cache_hit"] = False
        return envelope

    def map_site(self, url: str, limit: int = 100, max_depth: int = 3) -> dict[str, Any]:
        payload = {"url": url, "limit": limit, "max_depth": max_depth}
        return self._cached_call(
            "map",
            payload,
            lambda: self._get_client().map(
                url=url, limit=limit, max_depth=max_depth, include_usage=True
            ),
            estimated_credits=1,
        )

    def extract_urls(
        self,
        urls: Sequence[str],
        extract_depth: str = "basic",
        format: str = "markdown",
    ) -> dict[str, Any]:
        url_list = list(urls)
        payload = {"urls": url_list, "extract_depth": extract_depth, "format": format}
        est = max(1, (len(url_list) + 4) // 5)
        return self._cached_call(
            "extract",
            payload,
            lambda: self._get_client().extract(
                urls=url_list,
                extract_depth=extract_depth,
                format=format,
                include_usage=True,
            ),
            estimated_credits=est,
        )

    def search(
        self,
        query: str,
        search_depth: str = "advanced",
        include_domains: Sequence[str] | None = None,
        max_results: int = 5,
    ) -> dict[str, Any]:
        domains = list(include_domains) if include_domains else []
        payload = {
            "query": query,
            "search_depth": search_depth,
            "include_domains": domains,
            "max_results": max_results,
        }
        est = 2 if search_depth == "advanced" else 1
        return self._cached_call(
            "search",
            payload,
            lambda: self._get_client().search(
                query=query,
                search_depth=search_depth,
                include_domains=domains or None,
                max_results=max_results,
                include_usage=True,
            ),
            estimated_credits=est,
        )
