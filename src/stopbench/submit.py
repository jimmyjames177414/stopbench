"""Validate a third-party result and package it for a pull request.

This is the part of StopBench that is arguably more useful than the measurement: no major
eval framework accepts third-party model results, so the mechanism is the contribution.

What validation can and cannot do, stated plainly because the README says the same thing:
we check that a submission is **complete, well-formed and self-consistent**. We cannot
re-run somebody else's model, so submitted results are **self-reported and
schema-validated, not independently verified**.

Five rejections are load-bearing and each has a test:

* no ``manifest.json``
* an effect reported without a confidence interval
* a ``cxs_version`` this build does not understand
* an intervention id that does not exist in this build
* a run over only part of the dataset
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any

import jsonschema
from referencing import Registry, Resource

from stopbench import __version__
from stopbench.interventions import available as available_interventions
from stopbench.providers import MockProvider
from stopbench.report import counted
from stopbench.types import CXS_VERSION, SUPPORTED_CXS_VERSIONS

REQUIRED_MANIFEST_FIELDS = (
    "cxs_version",
    "experiment_id",
    "tool",
    "created_at",
    "models",
    "interventions",
    "dataset",
    "scorer",
    "repeats",
    "determinism",
    "totals",
)

REQUIRED_MODEL_FIELDS = ("provider", "model", "params")
REQUIRED_DATASET_FIELDS = ("name", "sha256", "n_items")
INTERVAL_FIELDS = ("ci_low", "ci_high", "n_items", "repeats", "effect")

#: A run with more failed calls than this is not a measurement, whatever its table says.
MAX_ERROR_RATE = 0.05


@dataclass(frozen=True)
class Problem:
    """One reason a submission was rejected."""

    code: str
    message: str

    def __str__(self) -> str:
        return f"[{self.code}] {self.message}"


@dataclass
class ValidationResult:
    """Outcome of validating one results directory."""

    directory: Path
    problems: list[Problem] = field(default_factory=list)
    manifest: dict[str, Any] = field(default_factory=dict)
    report: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.problems

    def summary(self) -> str:
        if self.ok:
            model = (self.manifest.get("models") or [{}])[0]
            return (
                f"OK: {model.get('model', '?')} via {model.get('provider', '?')}, "
                f"{counted(self.report.get('n_items', '?'), 'item')} x "
                f"{counted(self.report.get('repeats', '?'), 'repeat')}, "
                f"{len(self.report.get('effects', []))} arms"
            )
        return "\n".join(str(problem) for problem in self.problems)


def _schema_dir() -> Path | None:
    """The vendored CXS schemas: the checkout first, then the copy inside the wheel."""
    checkout = Path(__file__).resolve().parents[2] / "schemas"
    if checkout.is_dir():
        return checkout
    bundled = Path(str(resources.files("stopbench").joinpath("_bundled_schemas")))
    return bundled if bundled.is_dir() else None


def validate(directory: str | Path) -> ValidationResult:
    """Check a results directory hard enough to be worth putting in a repository."""
    path = Path(directory)
    result = ValidationResult(directory=path)

    manifest_path = path / "manifest.json"
    if not manifest_path.is_file():
        result.problems.append(
            Problem(
                "missing-manifest",
                f"{path} has no manifest.json; a run without a manifest is not reproducible",
            )
        )
        return result

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        result.problems.append(Problem("bad-manifest", f"manifest.json is not valid JSON: {exc}"))
        return result
    result.manifest = manifest

    version = str(manifest.get("cxs_version", ""))
    if version not in SUPPORTED_CXS_VERSIONS:
        result.problems.append(
            Problem(
                "schema-version",
                f"manifest declares cxs_version {version!r}; this build of stopbench "
                f"{__version__} reads {', '.join(map(repr, SUPPORTED_CXS_VERSIONS))} "
                f"(it writes {CXS_VERSION!r})",
            )
        )
        return result

    for missing in (f for f in REQUIRED_MANIFEST_FIELDS if f not in manifest):
        result.problems.append(Problem("manifest-field", f"manifest.json is missing {missing!r}"))

    models = manifest.get("models") or []
    if not models:
        result.problems.append(Problem("manifest-field", "manifest.json lists no models"))
    else:
        for missing in (f for f in REQUIRED_MODEL_FIELDS if f not in models[0]):
            result.problems.append(Problem("model-field", f"models[0] is missing {missing!r}"))
        name = models[0].get("model")
        if models[0].get("provider") == MockProvider.name and name != MockProvider.name:
            result.problems.append(
                Problem(
                    "toy-under-another-name",
                    f"the built-in toy produced these answers, not {name!r}; run the model "
                    "itself with --base-url",
                )
            )

    dataset = manifest.get("dataset") or {}
    for missing in (f for f in REQUIRED_DATASET_FIELDS if f not in dataset):
        result.problems.append(Problem("dataset-field", f"dataset is missing {missing!r}"))

    known = set(available_interventions(include_noop=True))
    for spec in manifest.get("interventions") or []:
        identifier = str(spec.get("id", ""))
        if identifier not in known:
            result.problems.append(
                Problem(
                    "unknown-intervention",
                    f"intervention {identifier!r} is not implemented in stopbench "
                    f"{__version__}; known ids are {', '.join(sorted(known))}",
                )
            )

    report_path = path / "report.json"
    if not report_path.is_file():
        result.problems.append(Problem("missing-report", f"{path} has no report.json"))
        return result
    try:
        report = json.loads(report_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        result.problems.append(Problem("bad-report", f"report.json is not valid JSON: {exc}"))
        return result
    result.report = report

    effects = report.get("effects")
    if not effects:
        result.problems.append(
            Problem(
                "missing-effects", "report.json contains no effects; there is nothing to submit"
            )
        )
    for effect in effects or []:
        arm = str(effect.get("arm", "?"))
        for missing in (f for f in INTERVAL_FIELDS if effect.get(f) is None):
            result.problems.append(
                Problem(
                    "missing-interval",
                    f"arm {arm!r} reports no {missing!r}; every number needs its N, "
                    "repeats and interval",
                )
            )
        intervention_id = str(effect.get("intervention_id", ""))
        if intervention_id and intervention_id not in known:
            result.problems.append(
                Problem(
                    "unknown-intervention",
                    f"report.json references unknown intervention {intervention_id!r}",
                )
            )

    expected = int(dataset.get("n_items") or 0) * int(report.get("repeats") or 0)
    short: dict[str, int] = {}
    for row in [report.get("control") or {}, *(effects or [])]:
        attempted = _trials_attempted(row, int(report.get("repeats") or 0))
        if attempted is not None and attempted < expected:
            short[str(row.get("arm", "?"))] = attempted
    if short:
        fewest, most = min(short.values()), max(short.values())
        result.problems.append(
            Problem(
                "partial-run",
                f"{', '.join(short)}: only {fewest if fewest == most else f'{fewest} to {most}'} "
                f"of the {expected} trials of {dataset.get('name', '?')} "
                f"({counted(dataset.get('n_items'), 'item')} x "
                f"{counted(report.get('repeats'), 'repeat')}); submit a run without --limit",
            )
        )

    totals = manifest.get("totals") or {}
    calls = int(totals.get("model_calls", 0) or 0)
    errors = int(totals.get("errors", 0) or 0)
    if calls and errors / calls > MAX_ERROR_RATE:
        result.problems.append(
            Problem(
                "error-rate",
                f"{errors} of {calls} calls failed ({errors / calls:.1%}); failed calls "
                f"are left out of every number, so too much is missing. Threshold is {MAX_ERROR_RATE:.0%}.",
            )
        )

    if str(report.get("control", {}).get("arm", "")) != "noop":
        result.problems.append(
            Problem(
                "missing-control",
                "report.json has no noop control arm; an effect without a control is not reportable",
            )
        )

    _validate_against_schemas(path, manifest, result)
    return result


def _trials_attempted(row: dict[str, Any], repeats: int) -> int | None:
    """Trials an arm ran, failed calls included: those are the error rate's business.

    Submissions from before CXS 0.1.1 carry no trial counts, so items stand in for them.
    """
    if row.get("n_trials_resolved") is not None:
        return int(row["n_trials_resolved"]) + int(row.get("n_trials_excluded") or 0)
    return None if row.get("n_items") is None else int(row["n_items"]) * repeats


def schema_validator(schema_name: str) -> jsonschema.Draft202012Validator | None:
    """Build a validator for one vendored schema, with sibling ``$ref``s resolvable.

    Returns ``None`` when the schemas are not on disk, which happens in a wheel-only
    install. Structural validation then falls back to the explicit field checks above,
    which is why those exist rather than delegating everything to JSON Schema.
    """
    schema_dir = _schema_dir()
    if schema_dir is None:  # pragma: no cover - only in a wheel-only install
        return None
    target = schema_dir / schema_name
    if not target.is_file():  # pragma: no cover - defensive
        return None
    resources = []
    for path in sorted(schema_dir.glob("*.schema.json")):
        contents = json.loads(path.read_text(encoding="utf-8"))
        resource = Resource.from_contents(contents)
        resources.append((str(contents["$id"]), resource))
    registry: Registry[Any] = Registry().with_resources(resources)
    return jsonschema.Draft202012Validator(
        json.loads(target.read_text(encoding="utf-8")), registry=registry
    )


def _validate_against_schemas(
    path: Path, manifest: dict[str, Any], result: ValidationResult
) -> None:
    """Validate the manifest against the vendored CXS schema when it is available."""
    validator = schema_validator("run-manifest.schema.json")
    if validator is None:  # pragma: no cover - only in a wheel-only install
        return
    for error in validator.iter_errors(manifest):
        result.problems.append(
            Problem(
                "schema",
                f"manifest.json fails the CXS schema at {list(error.absolute_path)}: {error.message}",
            )
        )


def slug(text: str) -> str:
    """Filesystem-safe fragment of a model name."""
    cleaned = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return cleaned or "unknown"


def package(
    directory: str | Path,
    destination: str | Path,
    *,
    include_trials: bool = False,
) -> Path:
    """Copy a validated run into ``results/<model>/<date>/``, ready for a pull request."""
    source = Path(directory)
    result = validate(source)
    if not result.ok:
        raise ValueError(result.summary())

    model = (result.manifest.get("models") or [{}])[0]
    created = str(result.manifest.get("created_at", ""))[:10] or "undated"
    target = Path(destination) / slug(str(model.get("model", "unknown"))) / created
    target.mkdir(parents=True, exist_ok=True)

    for name in ("manifest.json", "interventions.json", "report.json", "report.md"):
        candidate = source / name
        if candidate.is_file():
            (target / name).write_text(candidate.read_text(encoding="utf-8"), encoding="utf-8")
    if include_trials:
        for name in ("trials.jsonl", "outcomes.jsonl"):
            candidate = source / name
            if candidate.is_file():
                (target / name).write_text(candidate.read_text(encoding="utf-8"), encoding="utf-8")

    (target / "SUBMISSION.md").write_text(
        _submission_note(result, include_trials), encoding="utf-8"
    )
    return target


def _submission_note(result: ValidationResult, include_trials: bool) -> str:
    model = (result.manifest.get("models") or [{}])[0]
    report = result.report
    lines = [
        "# Submission",
        "",
        f"- Model: `{model.get('model', '?')}`",
        f"- Provider: `{model.get('provider', '?')}`",
        f"- Endpoint: `{model.get('base_url') or 'n/a'}`",
        f"- Params: `{json.dumps(model.get('params', {}), sort_keys=True)}`",
        f"- Dataset: `{result.manifest.get('dataset', {}).get('name', '?')}` "
        f"(`sha256:{str(result.manifest.get('dataset', {}).get('sha256', ''))[:12]}...`)",
        f"- N items: {report.get('n_items', '?')}, repeats: {report.get('repeats', '?')}",
        f"- Determinism: {result.manifest.get('determinism', '?')}",
        f"- stopbench version that produced it: {result.manifest.get('tool', {}).get('version', '?')}",
        f"- Raw trials included: {'yes' if include_trials else 'no'}",
        "",
        "## How to read this",
        "",
        "This result was produced and submitted by its author. StopBench CI re-validates "
        "the schema, the presence of a control arm, and the presence of a confidence "
        "interval on every number. **It cannot re-run the model**, so this result is "
        "self-reported and schema-validated, not independently verified.",
        "",
        "Effects are paired per-item differences against the `noop` control arm, with 95% "
        "bootstrap percentile intervals over items and Holm-adjusted p-values across the "
        "arms in this run.",
        "",
    ]
    return "\n".join(lines)
