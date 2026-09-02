"""Content-addressed response cache.

A benchmark run is mostly re-running things you already paid for. The key is
``sha256(provider | base_url | model | params | messages | repeat_index)``; ``repeat_index``
is in there because at a non-zero temperature the fifth repeat is a genuinely different
draw, and collapsing repeats onto one cached answer would silently destroy the variance
the statistics depend on.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from stopbench.providers import CompletionRequest, CompletionResponse, Provider


def default_cache_dir() -> Path:
    """``$XDG_CACHE_HOME/stopbench`` if set, else ``~/.cache/stopbench``."""
    base = os.environ.get("XDG_CACHE_HOME")
    return (Path(base) if base else Path.home() / ".cache") / "stopbench"


class DiskCache:
    """One JSON file per response, sharded by the first two hex characters."""

    def __init__(self, directory: str | os.PathLike[str] | None = None) -> None:
        self.directory = Path(directory) if directory is not None else default_cache_dir()

    def _path(self, key: str) -> Path:
        return self.directory / key[:2] / f"{key}.json"

    def get(self, key: str) -> CompletionResponse | None:
        path = self._path(key)
        if not path.is_file():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        return CompletionResponse(
            text=str(payload.get("text", "")),
            usage={str(k): int(v) for k, v in (payload.get("usage") or {}).items()},
            latency_ms=int(payload.get("latency_ms", 0)),
            cached=True,
        )

    def put(self, key: str, response: CompletionResponse) -> None:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                {
                    "text": response.text,
                    "usage": response.usage,
                    "latency_ms": response.latency_ms,
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )


class CachedProvider:
    """Wraps a provider with a :class:`DiskCache` and counts hits and misses."""

    def __init__(self, inner: Provider, cache: DiskCache | None) -> None:
        self.inner = inner
        self.cache = cache
        self.name = inner.name
        self.base_url = inner.base_url
        self.hits = 0
        self.misses = 0

    def complete(self, request: CompletionRequest) -> CompletionResponse:
        if self.cache is None:
            self.misses += 1
            return self.inner.complete(request)
        key = request.cache_key(self.inner.name, self.inner.base_url)
        hit = self.cache.get(key)
        if hit is not None:
            self.hits += 1
            return hit
        self.misses += 1
        response = self.inner.complete(request)
        self.cache.put(key, response)
        return response
