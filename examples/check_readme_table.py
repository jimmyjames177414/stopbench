#!/usr/bin/env python3
"""Re-run the offline demo and check the README's tables against its real output.

The cardinal rule of this repository is that no number appears anywhere unless something
actually produced it. This script is the machine that enforces it for the README: it runs
the demo from the committed synthetic cassettes, extracts the effect tables, and diffs
them against the blocks between the ``<!-- DEMO:...:START -->`` markers.

    python examples/check_readme_table.py            # check, exit 1 on a mismatch
    python examples/check_readme_table.py --write    # regenerate the README blocks

A hand-edited table therefore cannot survive a pull request. CI runs the check form.
"""

from __future__ import annotations

import argparse
import re
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from stopbench import datasets, interventions  # noqa: E402
from stopbench.providers import CassetteProvider  # noqa: E402
from stopbench.report import render_markdown  # noqa: E402
from stopbench.runner import RunConfig, run  # noqa: E402

README = REPO_ROOT / "README.md"
CASSETTES = REPO_ROOT / "examples" / "cassettes"
REPEATS = 3


def demo_table(dataset_name: str, out_dir: Path) -> str:
    """Run one offline demo and return its effect table plus the control line."""
    dataset = datasets.load(dataset_name)
    config = RunConfig(
        dataset=dataset,
        interventions=interventions.resolve("all"),
        sides=["instruction", "context"],
        repeats=REPEATS,
    )
    result = run(
        config,
        CassetteProvider(CASSETTES / f"{dataset_name}.jsonl"),
        model="mock",
        params={"temperature": 0.0, "max_tokens": 64},
        out_dir=out_dir,
    )
    if result.manifest.totals["errors"]:
        raise SystemExit(
            f"{dataset_name}: {result.manifest.totals['errors']} calls errored. "
            "Re-record the cassettes with examples/record_cassette.py."
        )
    rendered = render_markdown(result.report)
    control = next(line for line in rendered.splitlines() if line.startswith("- **Control (noop)"))
    start = rendered.index("| Intervention |")
    end = rendered.index("\n\n", start)
    return f"{control}\n\n{rendered[start:end]}"


def block(name: str) -> tuple[re.Pattern[str], str, str]:
    opening = f"<!-- DEMO:{name}:START -->"
    closing = f"<!-- DEMO:{name}:END -->"
    pattern = re.compile(re.escape(opening) + r"(.*?)" + re.escape(closing), re.DOTALL)
    return pattern, opening, closing


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="regenerate the README blocks")
    args = parser.parse_args()

    text = README.read_text(encoding="utf-8")
    failures: list[str] = []

    with tempfile.TemporaryDirectory() as scratch:
        for name in ("qa-boolean", "instruct-format"):
            produced = demo_table(name, Path(scratch) / name)
            pattern, opening, closing = block(name)
            match = pattern.search(text)
            if match is None:
                failures.append(f"README has no {opening} ... {closing} block")
                continue
            if args.write:
                text = pattern.sub(
                    lambda _m, p=produced, o=opening, c=closing: f"{o}\n{p}\n{c}",  # type: ignore[misc]
                    text,
                    count=1,
                )
            elif match.group(1).strip() != produced.strip():
                failures.append(
                    f"README block {name!r} does not match the demo output.\n"
                    f"--- README ---\n{match.group(1)}\n--- actual ---\n{produced}"
                )

    if args.write:
        README.write_text(text, encoding="utf-8")
        print("README demo blocks regenerated from real output.")
        return 0

    if failures:
        for failure in failures:
            print(failure, file=sys.stderr)
        print(
            "\nRegenerate with: python examples/check_readme_table.py --write",
            file=sys.stderr,
        )
        return 1
    print("README demo tables match the offline demo output.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
