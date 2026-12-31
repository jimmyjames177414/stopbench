"""CLI surface. Exercised through ``main()`` so the argument wiring is covered too."""

from __future__ import annotations

import json
from pathlib import Path
from typing import ClassVar

import pytest

from stopbench import cli
from stopbench.cli import main
from stopbench.providers import CompletionRequest, CompletionResponse

REPO_ROOT = Path(__file__).resolve().parents[1]
QA_CASSETTE = REPO_ROOT / "examples" / "cassettes" / "qa-boolean.jsonl"


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])
    assert exit_info.value.code == 0
    assert "stopbench" in capsys.readouterr().out


def test_list_shows_datasets_interventions_and_the_not_yet_built_list(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["list"]) == 0
    out = capsys.readouterr().out
    assert "qa-boolean" in out
    assert "150 items" in out
    assert "negation" in out
    assert "exception-language" in out
    assert "Not implemented yet" in out


def test_dry_run_prints_a_cost_and_calls_nothing(capsys: pytest.CaptureFixture[str]) -> None:
    assert (
        main(
            [
                "run",
                "--dataset",
                "qa-boolean",
                "--interventions",
                "negation",
                "--limit",
                "4",
                "--repeats",
                "2",
                "--dry-run",
            ]
        )
        == 0
    )
    payload = json.loads(capsys.readouterr().out)
    assert payload["model_calls"] == 3 * 4 * 2
    assert payload["estimated_prompt_tokens"] > 0


def test_run_against_the_mock_writes_a_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(
        [
            "run",
            "--dataset",
            "qa-boolean",
            "--interventions",
            "negation",
            "--sides",
            "context",
            "--limit",
            "6",
            "--repeats",
            "2",
            "--no-cache",
            "--quiet",
            "--out",
            str(tmp_path),
            "--bootstrap-resamples",
            "200",
        ]
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "Effects versus the control arm" in out
    assert "95% CI" in out
    assert next(tmp_path.glob("*/manifest.json")).is_file()


def test_run_against_the_cassette_needs_no_network(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(
        [
            "run",
            "--dataset",
            "qa-boolean",
            "--interventions",
            "negation",
            "--sides",
            "context",
            "--repeats",
            "3",
            "--no-cache",
            "--quiet",
            "--provider",
            "cassette",
            "--cassette",
            str(QA_CASSETTE),
            "--model",
            "mock",
            "--out",
            str(tmp_path),
            "--bootstrap-resamples",
            "500",
        ]
    )
    assert code == 0
    assert "negation" in capsys.readouterr().out


def test_report_rebuilds_from_raw_trials_without_calling_a_model(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    main(
        [
            "run",
            "--dataset",
            "qa-boolean",
            "--interventions",
            "negation",
            "--sides",
            "context",
            "--limit",
            "6",
            "--repeats",
            "2",
            "--no-cache",
            "--quiet",
            "--out",
            str(tmp_path),
            "--bootstrap-resamples",
            "200",
        ]
    )
    capsys.readouterr()
    directory = next(tmp_path.glob("*/manifest.json")).parent
    assert main(["report", str(directory), "--bootstrap-resamples", "200"]) == 0
    assert "Effects versus the control arm" in capsys.readouterr().out


def test_submit_check_accepts_the_good_fixture(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["submit", str(REPO_ROOT / "tests/fixtures/submissions/good"), "--check"]) == 0
    assert capsys.readouterr().out.startswith("OK:")


@pytest.mark.parametrize(
    "fixture",
    ["missing-manifest", "missing-intervals", "wrong-version", "unknown-intervention"],
)
def test_submit_check_rejects_each_malformed_fixture(
    fixture: str, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(["submit", str(REPO_ROOT / "tests/fixtures/submissions" / fixture), "--check"])
    assert code == 2
    assert capsys.readouterr().out.startswith("[")


def test_apply_transforms_text_for_inspection(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["apply", "articles", "--text", "The cat sat on a mat."]) == 0
    captured = capsys.readouterr()
    assert captured.out.strip() == "Cat sat on mat."
    assert "tokens" in captured.err


def test_apply_reports_an_unknown_intervention(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["apply", "subjunctive-mood", "--text", "x"]) == 1
    assert "error:" in capsys.readouterr().err


def test_unknown_side_is_rejected() -> None:
    with pytest.raises(SystemExit, match="unknown side"):
        main(["run", "--dataset", "qa-boolean", "--sides", "middle", "--dry-run"])


def test_cassette_provider_requires_a_path() -> None:
    with pytest.raises(SystemExit, match="--cassette"):
        main(["run", "--dataset", "qa-boolean", "--provider", "cassette", "--no-cache"])


def test_openai_compatible_requires_a_base_url() -> None:
    with pytest.raises(SystemExit, match="--base-url"):
        main(["run", "--dataset", "qa-boolean", "--provider", "openai-compatible", "--no-cache"])


def test_unknown_dataset_exits_one(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["run", "--dataset", "does-not-exist", "--dry-run"]) == 1
    assert "error:" in capsys.readouterr().err


class _Endpoint:
    """Stands in for the real adapter and remembers which model it was asked for."""

    name = "openai-compatible"
    asked: ClassVar[list[str]] = []

    def __init__(self, *, base_url: str, api_key: str | None = None) -> None:
        self.base_url = base_url

    def complete(self, request: CompletionRequest) -> CompletionResponse:
        self.asked.append(request.model)
        return CompletionResponse(text="no")


def test_a_base_url_asks_the_model_behind_it_and_not_the_toy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The README's command has no --provider. It once ran the toy under the model's name."""
    monkeypatch.setattr(cli, "OpenAICompatible", _Endpoint)
    monkeypatch.setattr(_Endpoint, "asked", [])
    command = ["run", "--dataset", "qa-boolean", "--interventions", "negation", "--limit", "2"]
    command += ["--repeats", "1", "--no-cache", "--quiet", "--bootstrap-resamples", "50"]
    command += ["--model", "qwen3:8b", "--base-url", "http://localhost:1/v1"]
    assert main([*command, "--out", str(tmp_path)]) == 0
    assert set(_Endpoint.asked) == {"qwen3:8b"}
    assert "`qwen3:8b` via `openai-compatible`" in capsys.readouterr().out


@pytest.mark.parametrize(
    "arguments",
    [
        ["--model", "qwen3:8b"],
        ["--model", "qwen3:8b", "--provider", "mock"],
        ["--provider", "mock", "--base-url", "http://localhost:1/v1"],
    ],
)
def test_the_toy_refuses_to_answer_for_a_real_model(arguments: list[str], tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="built-in toy"):
        main(["run", "--dataset", "qa-boolean", "--no-cache", "--out", str(tmp_path), *arguments])
    assert not list(tmp_path.iterdir())
