"""Command line interface."""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from stopbench import __version__, datasets, interventions, scorers, submit
from stopbench.cache import CachedProvider, DiskCache
from stopbench.providers import CassetteProvider, MockProvider, OpenAICompatible, Provider
from stopbench.report import (
    build_report,
    counted,
    load_run,
    render_markdown,
    token_deltas_from_trials,
)
from stopbench.runner import MaxCallsExceeded, RunConfig, dry_run, run
from stopbench.types import Side


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="stopbench",
        description=(
            "Measure what deleting a linguistic category from a prompt does to a model, "
            "on the instruction side and on the context side, with an interval on every number."
        ),
    )
    parser.add_argument("--version", action="version", version=f"stopbench {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="show the datasets, interventions and scorers this build has")

    run_parser = sub.add_parser("run", help="run an experiment")
    run_parser.add_argument("--dataset", required=True, help="dataset name, e.g. qa-boolean")
    run_parser.add_argument("--dataset-version", default="v1")
    run_parser.add_argument(
        "--interventions",
        default="all",
        help="comma-separated intervention ids, or 'all'. The noop control is always added.",
    )
    run_parser.add_argument(
        "--sides",
        default="instruction,context",
        help="which halves of the prompt to ablate: instruction, context, both",
    )
    run_parser.add_argument(
        "--provider",
        default=None,
        choices=["openai-compatible", "mock", "cassette"],
        help="default: openai-compatible when --base-url is given, otherwise the offline toy",
    )
    run_parser.add_argument("--model", default="mock", help="model id passed to the provider")
    run_parser.add_argument("--base-url", default=None, help="OpenAI-compatible endpoint")
    run_parser.add_argument(
        "--api-key-env",
        default="STOPBENCH_API_KEY",
        help="environment variable holding the API key (never pass the key on the command line)",
    )
    run_parser.add_argument(
        "--cassette", default=None, help="cassette file for --provider cassette"
    )
    run_parser.add_argument("--repeats", type=int, default=5)
    run_parser.add_argument("--temperature", type=float, default=0.0)
    run_parser.add_argument("--max-tokens", type=int, default=64)
    run_parser.add_argument("--seed", type=int, default=7)
    run_parser.add_argument("--mode", default="delete", choices=["delete", "mask"])
    run_parser.add_argument("--limit", type=int, default=None, help="use only the first N items")
    run_parser.add_argument("--out", default="results", help="directory to write the run into")
    run_parser.add_argument("--cache-dir", default=None)
    run_parser.add_argument("--no-cache", action="store_true")
    run_parser.add_argument("--dry-run", action="store_true", help="print the cost and stop")
    run_parser.add_argument(
        "--max-calls", type=int, default=None, help="hard stop after N model calls"
    )
    run_parser.add_argument(
        "--resume", action="store_true", help="skip trials already in trials.jsonl"
    )
    run_parser.add_argument("--experiment-id", default=None, help="reuse an id (with --resume)")
    run_parser.add_argument("--bootstrap-resamples", type=int, default=10_000)
    run_parser.add_argument("--notes", default="")
    run_parser.add_argument("--quiet", action="store_true")

    report_parser = sub.add_parser(
        "report", help="rebuild a report from raw trials, without calling any model"
    )
    report_parser.add_argument("directory")
    report_parser.add_argument("--bootstrap-resamples", type=int, default=10_000)
    report_parser.add_argument(
        "--write", action="store_true", help="overwrite report.json and report.md"
    )

    submit_parser = sub.add_parser(
        "submit", help="validate a result and package it for a pull request"
    )
    submit_parser.add_argument("directory")
    submit_parser.add_argument("--check", action="store_true", help="validate only; write nothing")
    submit_parser.add_argument(
        "--out", default="results", help="where to write the packaged submission"
    )
    submit_parser.add_argument("--include-trials", action="store_true")

    apply_parser = sub.add_parser("apply", help="apply one intervention to text, for inspection")
    apply_parser.add_argument("intervention")
    apply_parser.add_argument(
        "--text", default=None, help="text to transform; reads stdin when omitted"
    )
    apply_parser.add_argument("--mode", default="delete", choices=["delete", "mask"])

    pin_parser = sub.add_parser(
        "pin-dataset", help="recompute a dataset digest into its manifest.json"
    )
    pin_parser.add_argument("name")
    pin_parser.add_argument("--dataset-version", default="v1")

    return parser


def _make_provider(args: argparse.Namespace) -> Provider:
    name = args.provider or ("openai-compatible" if args.base_url else "mock")
    if name == "mock":
        # The toy must never answer under a real model's name, or for a real endpoint.
        if args.model != MockProvider.name or args.base_url:
            raise SystemExit(
                f"--model {args.model} would be answered by the built-in toy, not by a model. "
                "For a real model give its --base-url and leave out --provider mock; for the "
                "toy leave out --model and --base-url."
            )
        return MockProvider(seed=args.seed)
    if name == "cassette":
        if not args.cassette:
            raise SystemExit("--provider cassette requires --cassette PATH")
        return CassetteProvider(args.cassette)
    if not args.base_url:
        raise SystemExit("--provider openai-compatible requires --base-url")
    return OpenAICompatible(base_url=args.base_url, api_key=os.environ.get(args.api_key_env))


def _parse_sides(raw: str) -> list[Side]:
    allowed = {"instruction", "context", "both"}
    sides: list[Side] = []
    for part in raw.split(","):
        name = part.strip()
        if not name:
            continue
        if name not in allowed:
            raise SystemExit(f"unknown side {name!r}; choose from {', '.join(sorted(allowed))}")
        sides.append(name)  # type: ignore[arg-type]
    if not sides:
        raise SystemExit("--sides needs at least one of: instruction, context, both")
    return sides


def _cmd_list() -> int:
    print("Datasets:")
    for name in datasets.available():
        try:
            dataset = datasets.load(name)
        except datasets.DatasetError as exc:
            print(f"  {name:22s} (unloadable: {exc})")
            continue
        print(f"  {name:22s} {dataset.n_items:4d} items  sha256:{dataset.sha256[:12]}...")
    print()
    print("Interventions (the noop control is always added to a run):")
    for name in interventions.available():
        intervention = interventions.get(name)
        print(f"  {name:22s} {intervention.description.splitlines()[0]}")
        if intervention.replication_target is not None:
            print(
                f"  {'':22s} replication target {intervention.replication_target * 100:.2f} pp "
                f"- {intervention.replication_target_source}"
            )
    print()
    print("Scorers:")
    for name in scorers.available():
        print(f"  {name}")
    print()
    print("Not implemented yet, one pre-written issue each in docs/open-issues/:")
    print("  punctuation, stopwords-classical, politeness, modals, prepositions,")
    print("  conjunctions, quantifiers, discourse-markers, hedging, case-and-whitespace")
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    dataset = datasets.load(args.dataset, args.dataset_version)
    config = RunConfig(
        dataset=dataset,
        interventions=interventions.resolve(args.interventions),
        sides=_parse_sides(args.sides),
        repeats=args.repeats,
        mode=args.mode,
        seed=args.seed,
        resamples=args.bootstrap_resamples,
        max_calls=args.max_calls,
        limit=args.limit,
        notes=args.notes,
    )

    if args.dry_run:
        estimate = dry_run(config)
        print(json.dumps(estimate.to_dict(), indent=2))
        print(
            f"\n{estimate.model_calls} model calls across {len(estimate.arms)} arms "
            f"({counted(estimate.n_items, 'item')} x {counted(estimate.repeats, 'repeat')}). "
            f"Roughly {estimate.estimated_prompt_tokens:,} prompt tokens by our own estimator, "
            "which is not a provider tokenizer.",
            file=sys.stderr,
        )
        return 0

    cache = None if args.no_cache else DiskCache(args.cache_dir)
    provider = CachedProvider(_make_provider(args), cache)
    params: dict[str, Any] = {"temperature": args.temperature, "max_tokens": args.max_tokens}

    def progress(arm: str, done: int, total: int) -> None:
        if not args.quiet:
            print(f"  {done}/{total} ({arm})", file=sys.stderr)

    try:
        result = run(
            config,
            provider,
            model=args.model,
            params=params,
            out_dir=args.out,
            cache_hits=lambda: (provider.hits, provider.misses),
            progress=progress,
            resume=args.resume,
            experiment_id=args.experiment_id,
        )
    except MaxCallsExceeded as exc:
        print(str(exc), file=sys.stderr)
        return 3

    print(render_markdown(result.report))
    print(f"Written to {result.directory}", file=sys.stderr)
    errors = int(result.manifest.totals.get("errors", 0))
    if errors:
        print(
            f"WARNING: {errors} of {result.manifest.totals.get('model_calls', 0)} calls failed. "
            "They are left out of every number above, so this run is not complete. Inspect "
            f"{result.directory}/trials.jsonl before reporting anything from it.",
            file=sys.stderr,
        )
        return 4
    return 0


def _cmd_report(args: argparse.Namespace) -> int:
    manifest, trials, outcomes = load_run(args.directory)
    report = build_report(
        manifest,
        trials,
        outcomes,
        token_deltas_from_trials(trials),
        resamples=args.bootstrap_resamples,
        seed=manifest.seed or 7,
    )
    rendered = render_markdown(report)
    print(rendered)
    if args.write:
        directory = Path(args.directory)
        (directory / "report.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )
        (directory / "report.md").write_text(rendered, encoding="utf-8")
        print(f"Rewrote {directory}/report.json and report.md", file=sys.stderr)
    return 0


def _cmd_submit(args: argparse.Namespace) -> int:
    result = submit.validate(args.directory)
    print(result.summary())
    if not result.ok:
        return 2
    if args.check:
        return 0
    target = submit.package(args.directory, args.out, include_trials=args.include_trials)
    print(f"Packaged into {target}", file=sys.stderr)
    print(
        "Open a pull request adding that directory. CI re-validates the schema; it cannot "
        "re-run your model, so the result will be labelled self-reported.",
        file=sys.stderr,
    )
    return 0


def _cmd_apply(args: argparse.Namespace) -> int:
    text = args.text if args.text is not None else sys.stdin.read()
    intervention = interventions.get(args.intervention)
    result = intervention.apply_measured(text, mode=args.mode)
    print(result.text)
    print(
        f"\n[{intervention.id}] tokens {result.tokens_before} -> {result.tokens_after} "
        f"({result.token_delta:+d}, estimator is approximate)",
        file=sys.stderr,
    )
    return 0


def _cmd_pin(args: argparse.Namespace) -> int:
    manifest = datasets.write_manifest(args.name, args.dataset_version)
    print(json.dumps(manifest, indent=2, sort_keys=True))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point. Returns a process exit code rather than raising."""
    parser = _build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "list":
            return _cmd_list()
        if args.command == "run":
            return _cmd_run(args)
        if args.command == "report":
            return _cmd_report(args)
        if args.command == "submit":
            return _cmd_submit(args)
        if args.command == "apply":
            return _cmd_apply(args)
        if args.command == "pin-dataset":
            return _cmd_pin(args)
    except (datasets.DatasetError, KeyError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    parser.error(f"unknown command {args.command!r}")  # argparse exits non-zero


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
