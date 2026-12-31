"""Model providers.

Three of them, and the ordering matters for what this repository is for:

* :class:`OpenAICompatible` is the real one. One adapter reaches Ollama, vLLM,
  LM Studio, llama.cpp, OpenRouter, Together, Groq, DeepSeek and OpenAI itself, so a
  contributor with a local model and no credit card can run the whole benchmark.
* :class:`MockProvider` is a **toy**, not a model. Its decision rule is a dozen lines of
  string matching, documented in ``docs/demo.md``. It exists so the test suite and the
  demo run with no network and no key.
* :class:`CassetteProvider` replays a recorded file and refuses to invent a response on a
  cache miss, so a demo can never silently become a fresh generation.

Nothing produced by the mock or a cassette may be reported as a model result. The
cassette file records ``origin: synthetic`` for exactly this reason.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

import httpx

Message = dict[str, str]


class ProviderError(RuntimeError):
    """A provider could not answer, and the run should say so rather than guess."""


@dataclass(frozen=True)
class CompletionRequest:
    """One model call."""

    messages: list[Message]
    model: str
    params: dict[str, Any]
    #: Included in the cache key: with a non-zero temperature, repeat 3 is a different
    #: question from repeat 1 even though the prompt bytes are identical.
    repeat_index: int = 0

    def cache_key(self, provider: str, base_url: str | None) -> str:
        payload = json.dumps(
            {
                "provider": provider,
                "base_url": base_url,
                "model": self.model,
                "params": self.params,
                "messages": self.messages,
                "repeat_index": self.repeat_index,
            },
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class CompletionResponse:
    """What a provider returned."""

    text: str
    usage: dict[str, int] = field(default_factory=dict)
    latency_ms: int = 0
    cached: bool = False


class Provider(Protocol):
    """Anything that can answer a :class:`CompletionRequest`."""

    name: str
    base_url: str | None

    def complete(
        self, request: CompletionRequest
    ) -> CompletionResponse:  # pragma: no cover - protocol
        ...


# --------------------------------------------------------------------------------------
# The real adapter
# --------------------------------------------------------------------------------------


class OpenAICompatible:
    """Any endpoint that speaks ``POST /v1/chat/completions``."""

    name = "openai-compatible"
    base_url: str | None

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str | None = None,
        timeout: float = 120.0,
        client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key or os.environ.get("STOPBENCH_API_KEY") or ""
        self._client = client or httpx.Client(timeout=timeout)

    def complete(self, request: CompletionRequest) -> CompletionResponse:
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        payload: dict[str, Any] = {
            "model": request.model,
            "messages": request.messages,
            **request.params,
        }
        started = time.perf_counter()
        try:
            response = self._client.post(
                f"{self.base_url}/chat/completions", json=payload, headers=headers
            )
            response.raise_for_status()
            body = response.json()
        except httpx.HTTPError as exc:
            raise ProviderError(f"{self.base_url}: {exc}") from exc
        latency_ms = int((time.perf_counter() - started) * 1000)

        try:
            text = body["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError(
                f"unexpected response shape from {self.base_url}: {body!r}"
            ) from exc

        raw_usage = body.get("usage") or {}
        usage = {
            "prompt_tokens": int(raw_usage.get("prompt_tokens", 0)),
            "completion_tokens": int(raw_usage.get("completion_tokens", 0)),
        }
        return CompletionResponse(text=text, usage=usage, latency_ms=latency_ms)


# --------------------------------------------------------------------------------------
# The offline toy
# --------------------------------------------------------------------------------------

_NEGATION_MARKERS = frozenset(
    {
        "not",
        "never",
        "no",
        "without",
        "neither",
        "nor",
        "cannot",
        "cant",
        "dont",
        "doesnt",
        "didnt",
        "wont",
        "isnt",
        "arent",
        "wasnt",
        "werent",
        "hasnt",
        "havent",
        "hadnt",
        "couldnt",
        "wouldnt",
        "shouldnt",
        "nobody",
        "none",
        "nothing",
    }
)

_FUNCTION_WORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "do",
        "does",
        "did",
        "of",
        "to",
        "in",
        "on",
        "at",
        "by",
        "for",
        "with",
        "and",
        "or",
        "it",
        "its",
        "that",
        "this",
        "as",
        "from",
        "may",
        "can",
        "will",
        "would",
        "should",
        "must",
        "any",
        "all",
        "some",
        "there",
        "their",
        "them",
        "they",
        "he",
        "she",
        "you",
    }
)

_WORD_RE = re.compile(r"[A-Za-z]+")
_TYPE_RE = re.compile(r"\b(string|integer|number|boolean|array)\b")
_KEY_RE = re.compile(r"'([A-Za-z_][A-Za-z0-9_]*)'")
_INT_RE = re.compile(r"-?\d+")
_SENTENCE_RE = re.compile(r"[^.!?]+[.!?]?")


class MockProvider:
    """A deterministic toy reader. Not a language model; do not report it as one.

    Two rules, both trivial and both documented in ``docs/demo.md``:

    * **Boolean QA.** Find the context sentence with the most content words in common
      with the question. Answer ``no`` when that sentence contains a negation marker,
      otherwise ``yes``.
    * **Structured output.** Read the required keys and their types out of the
      instruction, emit an object with canned values of those types, and take any
      integer field's value from the first number in the context. Wrap the object in a
      code fence *unless* the instruction contains a sentence that both negates and
      mentions a fence.

    A seeded flip on a fraction of calls gives repeats something to vary over; without it
    every confidence interval in the demo would be zero-width and meaningless.
    """

    name = "mock"
    base_url: str | None = None

    def __init__(self, *, seed: int = 7, noise: float = 0.08) -> None:
        self.seed = seed
        self.noise = noise

    def complete(self, request: CompletionRequest) -> CompletionResponse:
        instruction = "\n".join(m["content"] for m in request.messages if m["role"] == "system")
        user = "\n".join(m["content"] for m in request.messages if m["role"] != "system")
        noisy = self._noise_draw(request) < self.noise

        if "json" in instruction.lower():
            text = self._structured(instruction, user, noisy=noisy)
        else:
            text = self._boolean(user, noisy=noisy)
        return CompletionResponse(
            text=text,
            usage={
                "prompt_tokens": sum(len(_WORD_RE.findall(m["content"])) for m in request.messages),
                "completion_tokens": len(_WORD_RE.findall(text)),
            },
            latency_ms=0,
        )

    def _noise_draw(self, request: CompletionRequest) -> float:
        digest = hashlib.sha256(
            f"{self.seed}|{request.repeat_index}|{request.cache_key('mock', None)}".encode()
        ).digest()
        return int.from_bytes(digest[:4], "big") / 0xFFFFFFFF

    def _boolean(self, user: str, *, noisy: bool) -> str:
        context, question = _split_context_question(user)
        wanted = _content_words(question)
        best_sentence = ""
        best_overlap = -1
        carried: set[str] = set()
        for sentence in _SENTENCE_RE.findall(context):
            own = _content_words(sentence)
            # Crude coreference: a sentence whose subject is a pronoun is about whatever
            # the previous sentence was about, so it inherits those content words for
            # matching. Without this the toy always picks the sentence that names the
            # subject, which is rarely the sentence carrying the answer.
            effective = own | carried if _starts_with_pronoun(sentence) else own
            carried = own
            overlap = len(effective & wanted)
            if overlap > best_overlap:
                best_overlap = overlap
                best_sentence = sentence
        answer = (
            "no" if _content_words(best_sentence, keep_function=True) & _NEGATION_MARKERS else "yes"
        )
        if noisy:
            answer = "yes" if answer == "no" else "no"
        return answer

    def _structured(self, instruction: str, user: str, *, noisy: bool) -> str:
        if noisy:
            return "Sorry, I need more detail before I can produce that."
        obj = self._build_object(instruction, user)
        body = json.dumps(obj)
        if self._fence_is_forbidden(instruction):
            return body
        return f"```json\n{body}\n```"

    @staticmethod
    def _fence_is_forbidden(instruction: str) -> bool:
        for sentence in _SENTENCE_RE.findall(instruction):
            lowered = sentence.lower()
            if "fence" not in lowered:
                continue
            if set(_WORD_RE.findall(lowered)) & _NEGATION_MARKERS:
                return True
        return False

    @staticmethod
    def _build_object(instruction: str, user: str) -> dict[str, Any]:
        numbers = _INT_RE.findall(user)
        first_int = int(numbers[0]) if numbers else 0
        obj: dict[str, Any] = {}
        for key in dict.fromkeys(_KEY_RE.findall(instruction)):
            window = instruction[instruction.rfind(f"'{key}'") :][:90]
            match = _TYPE_RE.search(window)
            kind = match.group(1) if match else "string"
            if kind == "integer":
                obj[key] = first_int
            elif kind == "number":
                obj[key] = 1.5
            elif kind == "boolean":
                obj[key] = True
            elif kind == "array":
                obj[key] = ["value"]
            else:
                obj[key] = "value"
        return obj


def _split_context_question(user: str) -> tuple[str, str]:
    """The runner joins context and question with a blank line; split them back."""
    parts = user.rsplit("\n\n", 1)
    if len(parts) == 2:
        return parts[0], parts[1]
    return user, user


_LEADING_PRONOUNS = frozenset(
    {
        "it",
        "its",
        "they",
        "their",
        "them",
        "he",
        "she",
        "his",
        "her",
        "this",
        "these",
        "those",
        "both",
    }
)


def _starts_with_pronoun(sentence: str) -> bool:
    words = _WORD_RE.findall(sentence)
    return bool(words) and words[0].lower() in _LEADING_PRONOUNS


def _stem(word: str) -> str:
    """Strip one trailing plural/third-person ``s``. Crude on purpose."""
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _content_words(text: str, *, keep_function: bool = False) -> set[str]:
    words = {word.lower() for word in _WORD_RE.findall(text)}
    if keep_function:
        return words
    return {_stem(word) for word in words - _FUNCTION_WORDS}


# --------------------------------------------------------------------------------------
# Replay
# --------------------------------------------------------------------------------------


class CassetteProvider:
    """Replays responses recorded in a JSONL cassette. Never invents one."""

    name = "cassette"
    base_url: str | None

    def __init__(self, path: str | os.PathLike[str]) -> None:
        self.path = Path(path)
        self.base_url = None
        if not self.path.is_file():
            raise ProviderError(f"cassette not found: {self.path}")
        self.header: dict[str, Any] = {}
        self._entries: dict[str, str] = {}
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            record = json.loads(line)
            if record.get("record_type") == "header":
                self.header = record
                continue
            self._entries[str(record["key"])] = str(record["response"])
        if self.header.get("origin") not in {"synthetic", "recorded"}:
            raise ProviderError(
                f"{self.path}: cassette header must declare origin 'synthetic' or 'recorded'"
            )

    @property
    def origin(self) -> str:
        return str(self.header.get("origin", ""))

    def complete(self, request: CompletionRequest) -> CompletionResponse:
        key = request.cache_key(str(self.header.get("provider", "mock")), None)
        try:
            text = self._entries[key]
        except KeyError:
            raise ProviderError(
                f"cassette miss for {key[:12]}... in {self.path.name}. A cassette never "
                "generates: re-record it with `python examples/record_cassette.py`."
            ) from None
        return CompletionResponse(text=text, usage={}, latency_ms=0, cached=True)
