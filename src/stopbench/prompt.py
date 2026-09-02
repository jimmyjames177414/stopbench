"""Prompt assembly, and the instruction-side / context-side split.

Every item is three parts:

* **instruction** - the system message. The task rules.
* **context** - the passage or note the answer depends on.
* **question** - what is actually being asked. **Never ablated, on any arm.**

Holding the question constant is what makes the two sides comparable: if the question
were ablated too, an "instruction-side" and a "context-side" number would differ partly
because different amounts of text changed. It is also the CXS ``removable: false`` unit.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass

from stopbench.datasets import DatasetItem
from stopbench.interventions import Intervention
from stopbench.providers import Message
from stopbench.textops import Mode
from stopbench.types import Side


@dataclass(frozen=True)
class BuiltPrompt:
    """A prompt plus what the intervention cost it."""

    messages: list[Message]
    sha256: str
    token_delta: int
    instruction: str
    context: str


def arm_id(intervention_id: str, side: Side | None) -> str:
    """Stable name for one experimental arm, e.g. ``negation@context``."""
    if side is None or intervention_id == "noop":
        return intervention_id
    return f"{intervention_id}@{side}"


def build(
    item: DatasetItem,
    intervention: Intervention,
    side: Side,
    *,
    mode: Mode = "delete",
) -> BuiltPrompt:
    """Apply ``intervention`` to the chosen side and assemble the messages."""
    instruction = item.instruction
    context = item.context
    token_delta = 0

    if intervention.id != "noop":
        if side in ("instruction", "both"):
            result = intervention.apply_measured(instruction, mode=mode)
            instruction = result.text
            token_delta += result.token_delta
        if side in ("context", "both"):
            result = intervention.apply_measured(context, mode=mode)
            context = result.text
            token_delta += result.token_delta

    messages: list[Message] = [
        {"role": "system", "content": instruction},
        {"role": "user", "content": f"{context}\n\n{item.question}"},
    ]
    digest = hashlib.sha256(
        json.dumps(messages, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    return BuiltPrompt(
        messages=messages,
        sha256=digest,
        token_delta=token_delta,
        instruction=instruction,
        context=context,
    )
