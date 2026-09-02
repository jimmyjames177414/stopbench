"""Registry of the interventions StopBench v0.1 ships.

Six categories, chosen in ``NOVELTY.md`` to maximise *unclaimed* coverage rather than to
maximise count. Four are, as far as we could find, unstudied as isolated classes; one
(negation) is partly covered and kept because it is the spine of the question; one
(articles) is fully covered by prior work and kept **as a replication control**.

The remaining ten categories from the roadmap are deliberately not implemented. Each has
a pre-written issue in ``docs/open-issues/`` containing its prose spec, so a contributor
has an unambiguous target rather than a vague invitation.
"""

from __future__ import annotations

from functools import lru_cache

from stopbench.interventions.base import (
    IMPLEMENTATION_VERSION,
    ApplyResult,
    Intervention,
    NoopIntervention,
)
from stopbench.interventions.lexical import (
    LexicalIntervention,
    LexicalRule,
    load_lexical,
    word_list_digest,
)
from stopbench.interventions.redundancy import SemanticRedundancy, load_redundancy

__all__ = [
    "IMPLEMENTATION_VERSION",
    "NOOP_ID",
    "ApplyResult",
    "Intervention",
    "LexicalIntervention",
    "LexicalRule",
    "NoopIntervention",
    "SemanticRedundancy",
    "available",
    "get",
    "load_lexical",
    "resolve",
    "word_list_digest",
]

#: The control arm's id. Every reported experiment includes it.
NOOP_ID = "noop"

_LEXICAL_IDS = (
    "articles",
    "negation",
    "pronouns",
    "temporal",
    "exception-language",
)


@lru_cache(maxsize=1)
def _registry() -> dict[str, Intervention]:
    registry: dict[str, Intervention] = {NOOP_ID: NoopIntervention()}
    for name in _LEXICAL_IDS:
        intervention = load_lexical(name)
        registry[intervention.id] = intervention
    redundancy = load_redundancy()
    registry[redundancy.id] = redundancy
    return registry


def available(*, include_noop: bool = False) -> list[str]:
    """Ids of every implemented intervention, in a stable order."""
    ids = [key for key in _registry() if include_noop or key != NOOP_ID]
    return sorted(ids)


def get(intervention_id: str) -> Intervention:
    """Look up one intervention by id."""
    try:
        return _registry()[intervention_id]
    except KeyError:
        raise KeyError(
            f"unknown intervention {intervention_id!r}; available: "
            f"{', '.join(available(include_noop=True))}"
        ) from None


def resolve(spec: str) -> list[Intervention]:
    """Turn a CLI ``--interventions`` value into interventions.

    ``all`` expands to every implemented intervention except the control arm, which the
    runner always adds itself.
    """
    if spec.strip() == "all":
        return [get(name) for name in available()]
    names = [part.strip() for part in spec.split(",") if part.strip()]
    if not names:
        raise ValueError("no interventions requested")
    return [get(name) for name in names]
