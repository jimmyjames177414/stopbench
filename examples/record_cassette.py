#!/usr/bin/env python3
"""Record the cassettes the offline demo replays.

The cassettes in ``examples/cassettes/`` are **synthetic**: they are the output of
``stopbench.providers.MockProvider``, a twelve-line toy documented in ``docs/demo.md``.
They are not recordings of any language model, and the header line of every cassette says
``"origin": "synthetic"`` so that nothing downstream can mistake them for one.

Re-record after changing the mock, an intervention, or the datasets:

    python examples/record_cassette.py

Then re-run the demo and paste its real output into the README. Never hand-edit either.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from stopbench import __version__, datasets, interventions  # noqa: E402
from stopbench.prompt import build  # noqa: E402
from stopbench.providers import CompletionRequest, MockProvider  # noqa: E402
from stopbench.types import Side, utc_now  # noqa: E402

CASSETTE_DIR = REPO_ROOT / "examples" / "cassettes"
SIDES: list[Side] = ["instruction", "context"]
REPEATS = 3
SEED = 7


def record(dataset_name: str, out_path: Path) -> int:
    dataset = datasets.load(dataset_name)
    mock = MockProvider(seed=SEED)
    arms = [(interventions.get("noop"), None)] + [
        (interventions.get(name), side) for name in interventions.available() for side in SIDES
    ]

    header = {
        "record_type": "header",
        "origin": "synthetic",
        "generator": f"stopbench.providers.MockProvider(seed={SEED})",
        "generated_by": f"stopbench {__version__}",
        "generated_at": utc_now(),
        "provider": "mock",
        "dataset": f"{dataset.name}/{dataset.version}",
        "dataset_sha256": dataset.sha256,
        "repeats": REPEATS,
        "sides": SIDES,
        "warning": (
            "These responses were produced by a deterministic toy, not by a language "
            "model. Any number derived from them describes this fixture and must never "
            "be presented as a model result."
        ),
    }

    lines = [json.dumps(header, ensure_ascii=False)]
    for intervention, side in arms:
        for item in dataset.items:
            prompt = build(item, intervention, side or "context")
            for repeat in range(REPEATS):
                request = CompletionRequest(
                    messages=prompt.messages,
                    model="mock",
                    params={"temperature": 0.0, "max_tokens": 64},
                    repeat_index=repeat,
                )
                response = mock.complete(request)
                lines.append(
                    json.dumps(
                        {"key": request.cache_key("mock", None), "response": response.text},
                        ensure_ascii=False,
                    )
                )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(lines) - 1


def main() -> int:
    for name in ("qa-boolean", "instruct-format"):
        path = CASSETTE_DIR / f"{name}.jsonl"
        count = record(name, path)
        size_kb = path.stat().st_size / 1024
        print(f"{path.relative_to(REPO_ROOT)}: {count} synthetic responses ({size_kb:.0f} KiB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
