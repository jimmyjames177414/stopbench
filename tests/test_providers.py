"""Provider behaviour, with an emphasis on what they must refuse to do.

The cassette tests matter most: a replay provider that quietly generates on a miss would
let a "reproduced" demo silently become a fresh run, which is how a fixture turns into a
fabricated result.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from stopbench.cache import CachedProvider, DiskCache
from stopbench.providers import (
    CassetteProvider,
    CompletionRequest,
    CompletionResponse,
    MockProvider,
    OpenAICompatible,
    ProviderError,
)

REPO_ROOT = Path(__file__).resolve().parents[1]


def _request(content: str = "A passage. \n\nA question?", **kwargs: object) -> CompletionRequest:
    return CompletionRequest(
        messages=[
            {"role": "system", "content": "Answer yes or no."},
            {"role": "user", "content": content},
        ],
        model="mock",
        params={"temperature": 0.0},
        **kwargs,  # type: ignore[arg-type]
    )


def test_cache_key_changes_with_the_repeat_index() -> None:
    """At a non-zero temperature repeat 3 is a different draw, so it is a different key.

    Collapsing repeats onto one cached answer would silently zero the variance every
    confidence interval depends on.
    """
    first = _request(repeat_index=0).cache_key("mock", None)
    second = _request(repeat_index=1).cache_key("mock", None)
    assert first != second


def test_cache_key_is_stable_for_identical_requests() -> None:
    assert _request().cache_key("mock", None) == _request().cache_key("mock", None)


def test_mock_is_deterministic_for_the_same_request() -> None:
    mock = MockProvider()
    assert mock.complete(_request()).text == mock.complete(_request()).text


def test_mock_answers_no_when_the_matching_sentence_negates() -> None:
    mock = MockProvider(noise=0.0)
    negated = _request("The cafe does not open on Monday.\n\nIs the cafe open on Monday?")
    plain = _request("The cafe opens on Monday.\n\nIs the cafe open on Monday?")
    assert mock.complete(negated).text == "no"
    assert mock.complete(plain).text == "yes"


def test_mock_emits_bare_json_only_when_the_instruction_negates_the_fence() -> None:
    mock = MockProvider(noise=0.0)
    keyspec = "Return a JSON object with the keys 'name' and 'count'. The value of 'name' must be a string. The value of 'count' must be an integer."
    forbidden = CompletionRequest(
        messages=[
            {"role": "system", "content": f"{keyspec} Do not wrap the reply in a code fence."},
            {"role": "user", "content": "Note: 14 crates.\n\nDescribe it."},
        ],
        model="mock",
        params={},
    )
    permitted = CompletionRequest(
        messages=[
            {"role": "system", "content": f"{keyspec} Do wrap the reply in a code fence."},
            {"role": "user", "content": "Note: 14 crates.\n\nDescribe it."},
        ],
        model="mock",
        params={},
    )
    bare = mock.complete(forbidden).text
    assert json.loads(bare) == {"name": "value", "count": 14}
    assert mock.complete(permitted).text.startswith("```")


def test_cassette_refuses_to_invent_a_response() -> None:
    cassette = CassetteProvider(REPO_ROOT / "examples" / "cassettes" / "qa-boolean.jsonl")
    with pytest.raises(ProviderError, match="cassette miss"):
        cassette.complete(_request("A passage nobody recorded.\n\nA question?"))


def test_a_cassette_miss_does_not_publish_the_folder_it_lies_in() -> None:
    """The message is written into trials.jsonl, which --include-trials packs for sharing."""
    path = REPO_ROOT / "examples" / "cassettes" / "qa-boolean.jsonl"
    with pytest.raises(ProviderError) as miss:
        CassetteProvider(path).complete(_request("A passage nobody recorded.\n\nA question?"))
    assert path.name in str(miss.value)
    assert str(path.parent) not in str(miss.value)


def test_cassette_declares_its_origin_as_synthetic() -> None:
    """Nothing derived from this file may be presented as a model result."""
    cassette = CassetteProvider(REPO_ROOT / "examples" / "cassettes" / "qa-boolean.jsonl")
    assert cassette.origin == "synthetic"
    assert "not by a language model" in cassette.header["warning"]


def test_cassette_without_a_declared_origin_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "bad.jsonl"
    path.write_text(
        json.dumps({"record_type": "header", "provider": "mock"}) + "\n", encoding="utf-8"
    )
    with pytest.raises(ProviderError, match="origin"):
        CassetteProvider(path)


def test_missing_cassette_is_reported_clearly(tmp_path: Path) -> None:
    with pytest.raises(ProviderError, match="not found"):
        CassetteProvider(tmp_path / "nope.jsonl")


def test_disk_cache_round_trips_and_counts_hits(tmp_path: Path) -> None:
    inner = MockProvider()
    cached = CachedProvider(inner, DiskCache(tmp_path))
    first = cached.complete(_request())
    second = cached.complete(_request())
    assert first.text == second.text
    assert (cached.hits, cached.misses) == (1, 1)
    assert second.cached is True


def test_disk_cache_can_be_disabled(tmp_path: Path) -> None:
    cached = CachedProvider(MockProvider(), None)
    cached.complete(_request())
    cached.complete(_request())
    assert (cached.hits, cached.misses) == (0, 2)
    assert not list(tmp_path.iterdir())


def test_openai_compatible_posts_chat_completions_and_reads_the_usual_shape() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("Authorization")
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "no"}}],
                "usage": {"prompt_tokens": 11, "completion_tokens": 1},
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = OpenAICompatible(base_url="http://localhost:11434/v1", api_key="k", client=client)
    response = provider.complete(_request())
    assert isinstance(response, CompletionResponse)
    assert response.text == "no"
    assert response.usage == {"prompt_tokens": 11, "completion_tokens": 1}
    assert seen["url"] == "http://localhost:11434/v1/chat/completions"
    assert seen["auth"] == "Bearer k"
    assert seen["body"]["model"] == "mock"  # type: ignore[index]


def test_openai_compatible_turns_an_http_failure_into_a_provider_error() -> None:
    client = httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(503)))
    provider = OpenAICompatible(base_url="http://localhost:11434/v1", client=client)
    with pytest.raises(ProviderError):
        provider.complete(_request())


def test_the_api_key_never_reaches_the_cache_or_the_manifest(tmp_path: Path) -> None:
    """SECURITY.md promises this; here is the check behind the promise."""
    from stopbench.datasets import load
    from stopbench.interventions import get
    from stopbench.runner import RunConfig, run

    secret = "sk-do-not-write-me-anywhere"
    client = httpx.Client(
        transport=httpx.MockTransport(
            lambda _r: httpx.Response(200, json={"choices": [{"message": {"content": "no"}}]})
        )
    )
    provider = OpenAICompatible(base_url="http://localhost:11434/v1", api_key=secret, client=client)
    cache_dir = tmp_path / "cache"
    cached = CachedProvider(provider, DiskCache(cache_dir))
    result = run(
        RunConfig(
            dataset=load("qa-boolean"),
            interventions=[get("negation")],
            sides=["context"],
            repeats=1,
            limit=2,
            resamples=100,
        ),
        cached,
        model="pretend",
        params={"temperature": 0.0},
        out_dir=tmp_path / "out",
    )
    written = list(cache_dir.rglob("*.json")) + list(result.directory.iterdir())
    assert written
    for path in written:
        assert secret not in path.read_text(encoding="utf-8"), path
        assert "Authorization" not in path.read_text(encoding="utf-8"), path


def test_openai_compatible_rejects_an_unexpected_response_shape() -> None:
    client = httpx.Client(transport=httpx.MockTransport(lambda _r: httpx.Response(200, json={})))
    provider = OpenAICompatible(base_url="http://localhost:11434/v1", client=client)
    with pytest.raises(ProviderError, match="unexpected response shape"):
        provider.complete(_request())
