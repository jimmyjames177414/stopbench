"""CXS v0.1 objects as Python dataclasses.

CXS is a *file format*, not a package (see ``schemas/README.md``). These dataclasses are
StopBench's own view of it; the authority is ``schemas/*.schema.json``, and
``tests/test_cxs_conformance.py`` validates real run output against those schemas rather
than against this module.
"""

from __future__ import annotations

import platform
import secrets
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

#: The interchange version this build writes.
#:
#: 0.1.1 adds the three-valued ``Outcome.verdict``. StopBench emits it because it can
#: produce ``error`` outcomes, and a producer that can must. The amendment is additive,
#: so 0.1 files remain readable and ``submit`` accepts both.
CXS_VERSION = "0.1.1"
#: Versions this build will read. Rejecting 0.1 would defeat the point of an additive
#: amendment: results submitted before it must not stop validating.
SUPPORTED_CXS_VERSIONS = ("0.1", "0.1.1")

#: Which half of the prompt an intervention was applied to. The user's actual question is
#: never modified, on either side, so that the two sides stay comparable.
Side = Literal["instruction", "context", "both"]

Determinism = Literal["deterministic", "stochastic"]

#: CXS 0.1.1 ``Outcome.verdict``. ``passed`` is a boolean and cannot carry a third
#: outcome, so a trial that never resolved - a provider error - has no truthful value
#: to put there. Folding it into ``passed: false`` would put an unresolved trial into
#: the failure rate, which is precisely the error this benchmark exists to expose in
#: other people's evaluations.
OutcomeVerdict = Literal["true", "false", "inconclusive", "error"]
#: Verdicts that did not resolve. Never counted into any rate, by anything.
UNRESOLVED_VERDICTS = frozenset({"inconclusive", "error"})

_CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def utc_now() -> str:
    """RFC 3339 timestamp in UTC, to the second."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def new_ulid() -> str:
    """A 26-character time-sortable identifier (ULID layout, Crockford base32).

    Time-sortable matters here: results directories sort chronologically without a
    separate index.
    """
    value = (int(time.time() * 1000) << 80) | secrets.randbits(80)
    chars = []
    for _ in range(26):
        chars.append(_CROCKFORD[value & 0x1F])
        value >>= 5
    return "".join(reversed(chars))


@dataclass(frozen=True)
class ModelDescriptor:
    """What was asked, precisely enough to re-run it."""

    provider: str
    model: str
    params: dict[str, Any]
    base_url: str | None = None
    observed_at: str = field(default_factory=utc_now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "base_url": self.base_url,
            "model": self.model,
            "params": dict(self.params),
            "observed_at": self.observed_at,
        }


@dataclass(frozen=True)
class Trial:
    """One execution. Raw, never aggregated in place."""

    trial_id: str
    experiment_id: str
    intervention_id: str
    item_id: str
    repeat_index: int
    model: ModelDescriptor
    prompt_sha256: str
    response_text: str
    cached: bool
    latency_ms: int
    usage: dict[str, int]
    side: Side | None = None
    token_delta: int | None = None
    error: str | None = None
    observed_at: str = field(default_factory=utc_now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "trial_id": self.trial_id,
            "experiment_id": self.experiment_id,
            "intervention_id": self.intervention_id,
            "item_id": self.item_id,
            "repeat_index": self.repeat_index,
            "model": self.model.to_dict(),
            "prompt_sha256": self.prompt_sha256,
            "response_text": self.response_text,
            "cached": self.cached,
            "latency_ms": self.latency_ms,
            "usage": dict(self.usage),
            "side": self.side,
            "token_delta": self.token_delta,
            "error": self.error,
            "observed_at": self.observed_at,
        }


@dataclass(frozen=True)
class Outcome:
    """The scored result of a trial.

    Kept separate from :class:`Trial` so a run can be re-scored without re-calling the
    model, which is what makes cached raw results reusable across scorers.

    ``passed`` is **optional and omitted** when ``verdict`` is ``error`` or
    ``inconclusive``, per CXS 0.1.1. A reader that understands only ``passed`` then skips
    the record instead of silently misreading an unresolved trial as a failure, which is
    the desired failure mode.
    """

    trial_id: str
    scorer: str
    score: float
    verdict: OutcomeVerdict
    passed: bool | None = None
    detail: dict[str, Any] = field(default_factory=dict)

    @property
    def resolved(self) -> bool:
        """Did this trial produce an answer at all? Only these enter a rate."""
        return self.verdict not in UNRESOLVED_VERDICTS

    def to_dict(self) -> dict[str, Any]:
        record: dict[str, Any] = {
            "trial_id": self.trial_id,
            "scorer": self.scorer,
            # Required by the vendored schema even for an unresolved trial. It is a
            # placeholder, not a measurement: `verdict` is what a reader must branch on,
            # and StopBench's own aggregation ignores the score of any unresolved record.
            "score": self.score,
            "verdict": self.verdict,
            "detail": dict(self.detail),
        }
        if self.passed is not None:
            record["passed"] = self.passed
        return record


@dataclass
class RunManifest:
    """The reproducibility envelope, written once per run."""

    experiment_id: str
    tool: dict[str, str]
    models: list[dict[str, Any]]
    interventions: list[dict[str, Any]]
    dataset: dict[str, Any]
    scorer: str
    repeats: int
    seed: int | None
    determinism: Determinism
    cache: dict[str, int]
    totals: dict[str, int]
    environment: dict[str, str]
    sides: list[str]
    mode: str
    word_lists: dict[str, str]
    notes: str = ""
    cxs_version: str = CXS_VERSION
    created_at: str = field(default_factory=utc_now)

    def to_dict(self) -> dict[str, Any]:
        return {
            "cxs_version": self.cxs_version,
            "experiment_id": self.experiment_id,
            "tool": dict(self.tool),
            "created_at": self.created_at,
            "models": list(self.models),
            "interventions": list(self.interventions),
            "dataset": dict(self.dataset),
            "scorer": self.scorer,
            "repeats": self.repeats,
            "seed": self.seed,
            "determinism": self.determinism,
            "cache": dict(self.cache),
            "totals": dict(self.totals),
            "environment": dict(self.environment),
            "sides": list(self.sides),
            "mode": self.mode,
            "word_lists": dict(self.word_lists),
            "notes": self.notes,
        }


def environment_fingerprint() -> dict[str, str]:
    """Enough of the environment to explain a numeric difference between two runs."""
    return {
        "python": platform.python_version(),
        "platform": sys.platform,
        "machine": platform.machine(),
    }
