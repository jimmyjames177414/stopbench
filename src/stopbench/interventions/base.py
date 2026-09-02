"""The ``Intervention`` primitive: a named, reproducible transformation of text.

Every intervention obeys four rules, all of them enforced by tests:

* **Code-safe** - never modifies text inside a fenced code block, inline code, a URL or
  an email address.
* **Idempotent** - ``apply(apply(x)) == apply(x)``.
* **Repaired** - whitespace and punctuation are left in a sane state, and a sentence
  whose capitalised first word was deleted keeps its capital.
* **Measured** - reports the token delta it caused, because length is a confound.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass
from typing import Any

from stopbench.textops import Mode, estimate_tokens, protect, restore

#: Bumped when an intervention's rule changes in a way that would move numbers. It is
#: recorded in every run manifest so old results stay interpretable.
IMPLEMENTATION_VERSION = "v1"


@dataclass(frozen=True)
class ApplyResult:
    """The text an intervention produced plus what it cost."""

    text: str
    tokens_before: int
    tokens_after: int

    @property
    def token_delta(self) -> int:
        """Negative when the intervention removed material."""
        return self.tokens_after - self.tokens_before


class Intervention(abc.ABC):
    """Base class. Subclasses implement :meth:`_transform` on protected text only."""

    #: Stable identifier used on the command line, in results, and in submissions.
    id: str = ""
    #: CXS ``Intervention.kind``: one of ``remove``, ``replace``, ``reorder``, ``noop``.
    kind: str = "remove"
    #: One sentence, in plain English, matching ``docs/interventions.md`` exactly.
    description: str = ""
    #: CXS ``Intervention.selector``.
    selector: dict[str, Any]
    #: ``--mode mask`` only makes sense for word-level rules.
    supports_mask: bool = True
    #: The externally published effect this intervention exists to reproduce, in score
    #: units (0.01 == 1 accuracy point), with its source. Set only for replication
    #: controls. An arm with a target can be reported as UNDERPOWERED when the run's
    #: MDE is larger than it; an arm without one can only ever report a weaker null.
    replication_target: float | None = None
    replication_target_source: str | None = None

    def apply(self, text: str, *, mode: Mode = "delete") -> str:
        """Transform ``text``, leaving protected spans untouched."""
        if mode == "mask" and not self.supports_mask:
            raise ValueError(f"intervention {self.id!r} does not support --mode mask")
        if not text:
            return text
        masked, spans = protect(text)
        transformed = self._transform(masked, mode)
        return restore(transformed, spans)

    def apply_measured(self, text: str, *, mode: Mode = "delete") -> ApplyResult:
        """:meth:`apply`, plus the token delta it caused."""
        after = self.apply(text, mode=mode)
        return ApplyResult(
            text=after,
            tokens_before=estimate_tokens(text),
            tokens_after=estimate_tokens(after),
        )

    @abc.abstractmethod
    def _transform(self, text: str, mode: Mode) -> str:
        """Rewrite already-protected text. Never called with an empty string."""

    def to_spec(self) -> dict[str, Any]:
        """This intervention as a CXS ``Intervention`` object."""
        return {
            "id": self.id,
            "kind": self.kind,
            "selector": self.selector,
            "description": self.description,
            "deterministic": True,
            "implementation": f"stopbench.interventions.{self.id.replace('-', '_')}:"
            f"{IMPLEMENTATION_VERSION}",
            **(
                {
                    "replication_target": self.replication_target,
                    "replication_target_source": self.replication_target_source,
                }
                if self.replication_target is not None
                else {}
            ),
        }


class NoopIntervention(Intervention):
    """The control arm. Mandatory in every reported experiment.

    An effect size without a control is not an effect size, so this is not an optional
    convenience: :mod:`stopbench.runner` refuses to run without it.
    """

    id = "noop"
    kind = "noop"
    description = "Leave the prompt exactly as written. The control arm."
    supports_mask = True

    def __init__(self) -> None:
        self.selector = {"type": "none", "value": None}

    def _transform(self, text: str, mode: Mode) -> str:
        return text

    def apply(self, text: str, *, mode: Mode = "delete") -> str:
        return text
