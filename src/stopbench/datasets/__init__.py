"""Dataset loading, with a content hash so a reported number names its data.

A benchmark result that does not pin the exact bytes of the dataset it ran on is not
reproducible, so every load computes a digest over *all* files in the version directory
and compares it to the committed ``manifest.json``. A mismatch is an error, not a warning.
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

#: Overrides dataset discovery. Useful for a fork with its own items.
DATA_DIR_ENV = "STOPBENCH_DATA_DIR"


class DatasetError(RuntimeError):
    """Raised when a dataset is missing, malformed, or does not match its digest."""


@dataclass(frozen=True)
class DatasetItem:
    """One benchmark item, with the prompt already split into ablatable parts.

    ``instruction`` and ``context`` are the two sides of the instruction-vs-context
    comparison. ``question`` is deliberately **not** ablatable: it is the CXS
    ``removable: false`` unit, and holding it constant is what makes the two sides
    comparable to each other.
    """

    id: str
    task: str
    instruction: str
    context: str
    question: str
    scorer: str
    expected: Any
    labels: dict[str, Any]


@dataclass(frozen=True)
class Dataset:
    """A pinned collection of items."""

    name: str
    version: str
    items: tuple[DatasetItem, ...]
    sha256: str
    source: str
    licence: str
    created: str

    @property
    def n_items(self) -> int:
        return len(self.items)

    def descriptor(self) -> dict[str, Any]:
        """The CXS ``RunManifest.dataset`` object."""
        return {
            "name": f"{self.name}/{self.version}",
            "sha256": self.sha256,
            "n_items": self.n_items,
            "source": self.source,
            "licence": self.licence,
            "created": self.created,
        }


def data_root(override: str | os.PathLike[str] | None = None) -> Path:
    """Where the shipped datasets live.

    Order: explicit argument, then ``STOPBENCH_DATA_DIR``, then the repository checkout
    (this is what an editable install sees), then the copy bundled into the wheel.
    """
    if override is not None:
        return Path(override)
    env = os.environ.get(DATA_DIR_ENV)
    if env:
        return Path(env)
    checkout = Path(__file__).resolve().parents[3] / "data"
    if checkout.is_dir():
        return checkout
    bundled = Path(str(resources.files("stopbench").joinpath("_bundled_data")))
    if bundled.is_dir():
        return bundled
    raise DatasetError(
        "cannot locate the StopBench data directory; set "
        f"{DATA_DIR_ENV} to the directory containing qa-boolean/ and instruct-format/"
    )


def available(root: str | os.PathLike[str] | None = None) -> list[str]:
    """Names of every dataset found under the data root."""
    base = data_root(root)
    if not base.is_dir():
        return []
    return sorted(child.name for child in base.iterdir() if child.is_dir())


def digest_directory(directory: Path) -> tuple[str, dict[str, str]]:
    """Digest every non-manifest file in ``directory``.

    Returns the combined digest and the per-file digests. Combining is done over
    ``name:hash`` lines in sorted order so that adding a file changes the digest.
    """
    per_file: dict[str, str] = {}
    for path in sorted(directory.iterdir()):
        if not path.is_file() or path.name == "manifest.json":
            continue
        per_file[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    combined = hashlib.sha256(
        "".join(f"{name}:{digest}\n" for name, digest in sorted(per_file.items())).encode("utf-8")
    ).hexdigest()
    return combined, per_file


def load(
    name: str,
    version: str = "v1",
    *,
    root: str | os.PathLike[str] | None = None,
    verify: bool = True,
) -> Dataset:
    """Load a dataset and verify it against its committed digest."""
    directory = data_root(root) / name / version
    if not directory.is_dir():
        raise DatasetError(f"no dataset {name}/{version} under {data_root(root)}")

    manifest_path = directory / "manifest.json"
    if not manifest_path.is_file():
        raise DatasetError(f"{name}/{version} has no manifest.json")
    manifest: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))

    combined, _ = digest_directory(directory)
    if verify and combined != manifest.get("sha256"):
        raise DatasetError(
            f"{name}/{version} digest mismatch: files hash to {combined} but manifest.json "
            f"records {manifest.get('sha256')}. Regenerate with `stopbench pin-dataset`."
        )

    instructions: dict[str, str] = json.loads(
        (directory / "instructions.json").read_text(encoding="utf-8")
    )

    items: list[DatasetItem] = []
    seen: set[str] = set()
    for line_number, line in enumerate(
        (directory / "items.jsonl").read_text(encoding="utf-8").splitlines(), start=1
    ):
        if not line.strip():
            continue
        try:
            raw: dict[str, Any] = json.loads(line)
        except json.JSONDecodeError as exc:
            raise DatasetError(f"{name}/{version} line {line_number}: {exc}") from exc
        item = _build_item(raw, instructions, name, version, line_number)
        if item.id in seen:
            raise DatasetError(f"{name}/{version}: duplicate item id {item.id!r}")
        seen.add(item.id)
        items.append(item)

    if not items:
        raise DatasetError(f"{name}/{version} contains no items")

    return Dataset(
        name=name,
        version=version,
        items=tuple(items),
        sha256=combined,
        source=str(manifest.get("source", "")),
        licence=str(manifest.get("licence", "")),
        created=str(manifest.get("created", "")),
    )


def _build_item(
    raw: dict[str, Any],
    instructions: dict[str, str],
    name: str,
    version: str,
    line_number: int,
) -> DatasetItem:
    where = f"{name}/{version} line {line_number}"
    for required in ("id", "task", "instruction_id", "context", "question", "scorer", "expected"):
        if required not in raw:
            raise DatasetError(f"{where}: missing required field {required!r}")

    instruction_id = str(raw["instruction_id"])
    if instruction_id not in instructions:
        raise DatasetError(f"{where}: unknown instruction_id {instruction_id!r}")

    # The instruction is composed from a per-item key specification plus a shared frame.
    # The frame is what carries material for every intervention category, so that the
    # instruction-side arm is not vacuous.
    keyspec = str(raw.get("keyspec", "")).strip()
    frame = instructions[instruction_id]
    instruction = f"{keyspec} {frame}".strip() if keyspec else frame

    return DatasetItem(
        id=str(raw["id"]),
        task=str(raw["task"]),
        instruction=instruction,
        context=str(raw["context"]),
        question=str(raw["question"]),
        scorer=str(raw["scorer"]),
        expected=raw["expected"],
        labels=dict(raw.get("labels", {})),
    )


def write_manifest(
    name: str,
    version: str = "v1",
    *,
    root: str | os.PathLike[str] | None = None,
) -> dict[str, Any]:
    """Recompute and rewrite a dataset's ``manifest.json`` digest fields."""
    directory = data_root(root) / name / version
    manifest_path = directory / "manifest.json"
    manifest: dict[str, Any] = (
        json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
    )
    combined, per_file = digest_directory(directory)
    n_items = sum(
        1
        for line in (directory / "items.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    )
    manifest.update(
        {
            "name": name,
            "version": version,
            "sha256": combined,
            "files": per_file,
            "n_items": n_items,
        }
    )
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return manifest
