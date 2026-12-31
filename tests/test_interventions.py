"""Per-intervention correctness, adversarial cases, and the four binding rules.

"Remove articles" sounds unambiguous until you meet ``an hour``, ``the Hague``, a
contraction, a URL, a Markdown table or a fenced code block. Every one of those is a case
here, because an intervention that quietly mangles them produces a number that is about
the mangling rather than about the category.
"""

from __future__ import annotations

import pytest

from stopbench import interventions
from stopbench.interventions import NOOP_ID, get
from stopbench.textops import MASK_TOKEN

ALL_IDS = interventions.available()

# Text designed to break a naive implementation of every rule at once.
ADVERSARIAL = [
    "The cat sat on a mat for an hour.",
    "The Hague hosted the summit; the delegates did not stay.",
    "Do not delete it. Don't run it. He can't stay and she won't either.",
    "It's her file, not his. The IT department told us to keep ours.",
    "Before the meeting he had already left; afterwards, prior to lunch, they returned.",
    "Delete every file except the manifest, other than the ones apart from the archive.",
    "Visit https://example.com/a/the/an and mail a@the.example for the details.",
    "Use `the config` and `a --flag` inline.",
    "```python\nthe = a + an\nif not x:  # never remove this\n    pass\n```",
    "| the cat | an owl |\n| --- | --- |\n| the dog | a fox |",
    "- The first item.\n- An item that is not the second.\n1. The third.",
    "No entry without a pass. Neither staff nor visitors may enter.",
    "",
    "the",
    "A.",
    "Cannot and can't and shan't and ain't.",
    "Your entire reply must be the JSON object and nothing else. "
    "The entire reply must be the JSON object, and nothing else may be added.",
]


@pytest.mark.parametrize("intervention_id", ALL_IDS)
@pytest.mark.parametrize("text", ADVERSARIAL)
def test_idempotent(intervention_id: str, text: str) -> None:
    """apply(apply(x)) == apply(x). A rule that keeps eating its own output is not a rule."""
    intervention = get(intervention_id)
    once = intervention.apply(text)
    assert intervention.apply(once) == once


@pytest.mark.parametrize("intervention_id", ALL_IDS)
def test_idempotent_on_every_shipped_item(intervention_id: str, all_items: list[str]) -> None:
    """The same property over all 250 shipped items, not just the hand-picked cases."""
    intervention = get(intervention_id)
    for text in all_items:
        once = intervention.apply(text)
        assert intervention.apply(once) == once, text


@pytest.mark.parametrize("intervention_id", ALL_IDS)
def test_never_touches_a_fenced_code_block(intervention_id: str) -> None:
    fence = "```python\nthe = a + an\nif not x and never y:\n    return 'the'\n```"
    text = f"The preamble is not short.\n\n{fence}\n\nThe epilogue is not long."
    result = get(intervention_id).apply(text)
    assert fence in result


@pytest.mark.parametrize("intervention_id", ALL_IDS)
def test_never_touches_inline_code_or_urls(intervention_id: str) -> None:
    text = "Set `the not an` flag, see https://example.com/the/not/an and mail no@the.example."
    result = get(intervention_id).apply(text)
    assert "`the not an`" in result
    assert "https://example.com/the/not/an" in result
    assert "no@the.example" in result


@pytest.mark.parametrize("intervention_id", ALL_IDS)
def test_preserves_markdown_table_structure(intervention_id: str) -> None:
    table = "| the cat | an owl |\n| --- | --- |\n| the dog | a fox |"
    result = get(intervention_id).apply(table)
    assert [line.count("|") for line in result.splitlines()] == [3, 3, 3]
    assert "| --- | --- |" in result


@pytest.mark.parametrize("intervention_id", ALL_IDS)
def test_empty_text_is_unchanged(intervention_id: str) -> None:
    assert get(intervention_id).apply("") == ""


@pytest.mark.parametrize("intervention_id", ALL_IDS)
def test_removal_never_lengthens_text(intervention_id: str, all_items: list[str]) -> None:
    """Every shipped intervention is a deletion, so the token delta is never positive."""
    intervention = get(intervention_id)
    for text in all_items:
        assert intervention.apply_measured(text).token_delta <= 0


# --------------------------------------------------------------------------------------
# articles
# --------------------------------------------------------------------------------------


def test_articles_removes_a_an_the() -> None:
    assert get("articles").apply("The cat sat on a mat.") == "Cat sat on mat."


def test_articles_deletes_an_rather_than_rewriting_it() -> None:
    """ "an hour" becomes "hour", never "a hour" and never "n hour"."""
    result = get("articles").apply("She waited an hour and a day.")
    assert result == "She waited hour and day."


def test_articles_keeps_the_article_that_is_part_of_a_proper_name() -> None:
    result = get("articles").apply("The delegates met in the Hague, not in the capital.")
    assert "the Hague" in result
    assert "in capital" in result


def test_articles_promotes_the_capital_to_the_next_word() -> None:
    assert get("articles").apply("The owl flew. A fox ran.") == "Owl flew. Fox ran."


def test_articles_leaves_a_letter_that_belongs_to_a_code_like_a1() -> None:
    """The A of a paper size is not an article: "up to A1 size" once became "up to1 size"."""
    text = "Posters up to A1 size, on the A4 tray, from gate 3A."
    assert get("articles").apply(text) == "Posters up to A1 size, on A4 tray, from gate 3A."
    # The rule before this one was v1. A result has to say which of the two made it.
    assert get("articles").to_spec()["implementation"] == "stopbench.interventions.articles:v2"


def test_articles_does_not_match_inside_a_longer_word() -> None:
    result = get("articles").apply("Theatre and another anthem near the arena.")
    assert result.startswith("Theatre and another anthem near arena")


# --------------------------------------------------------------------------------------
# negation
# --------------------------------------------------------------------------------------


def test_negation_removes_markers() -> None:
    assert get("negation").apply("You must not go without a pass.") == "You must go a pass."


def test_negation_rewrites_contractions_to_the_positive_auxiliary() -> None:
    """Deleting the n't from "can't" would leave "ca"; each contraction is rewritten."""
    result = get("negation").apply("He can't stay, she won't go, and they don't care.")
    assert result == "He can stay, she will go, and they do care."


def test_negation_preserves_capitalisation_when_rewriting() -> None:
    assert get("negation").apply("Don't run it.") == "Do run it."


def test_negation_handles_cannot_as_one_word() -> None:
    assert get("negation").apply("It cannot be done.") == "It can be done."


def test_negation_removes_neither_nor() -> None:
    result = get("negation").apply("Neither staff nor visitors may enter.")
    assert "Neither" not in result
    assert " nor " not in result


# --------------------------------------------------------------------------------------
# pronouns
# --------------------------------------------------------------------------------------


def test_pronouns_removes_personal_and_possessive_forms() -> None:
    assert get("pronouns").apply("She told him about her file.") == "Told about file."


def test_pronouns_keeps_all_caps_acronyms() -> None:
    """ "the IT department" must survive; "it" as a word must not."""
    result = get("pronouns").apply("The IT department said it was ready in the US.")
    assert "IT department" in result
    assert "US" in result
    assert " it " not in result


def test_pronouns_rewrites_contractions_to_the_bare_verb() -> None:
    assert get("pronouns").apply("It's late and they're gone.") == "Is late and are gone."


def test_pronouns_leaves_relative_pronouns_alone() -> None:
    """who/which/that are deliberately out of scope; see pronouns.yaml notes."""
    result = get("pronouns").apply("The clerk who signed it said that they had left.")
    assert "who" in result
    assert "that" in result


# --------------------------------------------------------------------------------------
# temporal
# --------------------------------------------------------------------------------------


def test_temporal_removes_ordering_words_and_phrases() -> None:
    """The capital is promoted onto the surviving word when the sentence lost its first."""
    result = get("temporal").apply("Prior to lunch they left, and afterwards returned.")
    assert result == "Lunch they left, and returned."


def test_temporal_leaves_deliberately_excluded_words() -> None:
    """while / now / still / yet / once are excluded, each for a stated reason."""
    result = get("temporal").apply("While it is still quiet, now is once again the moment, yet.")
    for word in ("While", "still", "now", "once", "yet"):
        assert word in result


# --------------------------------------------------------------------------------------
# exception-language
# --------------------------------------------------------------------------------------


def test_exception_language_removes_multiword_phrases_as_a_unit() -> None:
    """ "except for" goes as one phrase, never leaving an orphan "for"."""
    result = get("exception-language").apply("Delete everything except for the manifest.")
    assert result == "Delete everything the manifest."


def test_exception_language_removes_the_data_loss_case() -> None:
    result = get("exception-language").apply("Delete every file except the manifest.")
    assert result == "Delete every file the manifest."


def test_exception_language_leaves_bare_but_and_save_alone() -> None:
    result = get("exception-language").apply("Save the file, but check it first.")
    assert result == "Save the file, but check it first."


# --------------------------------------------------------------------------------------
# semantic-redundancy
# --------------------------------------------------------------------------------------


def test_semantic_redundancy_removes_a_restatement_and_keeps_the_first_statement() -> None:
    text = (
        "Your entire reply must be the JSON object and nothing else. "
        "Keep it short. "
        "The entire reply must be the JSON object, and nothing else may be added."
    )
    result = get("semantic-redundancy").apply(text)
    assert result.startswith("Your entire reply must be the JSON object and nothing else.")
    assert "may be added" not in result
    assert "Keep it short." in result


def test_semantic_redundancy_never_compares_short_sentences() -> None:
    text = "Yes. No. Yes. No."
    assert get("semantic-redundancy").apply(text) == text


def test_semantic_redundancy_refuses_mask_mode() -> None:
    with pytest.raises(ValueError, match="mask"):
        get("semantic-redundancy").apply("Some text.", mode="mask")


# --------------------------------------------------------------------------------------
# mask mode, registry, specs
# --------------------------------------------------------------------------------------


def test_mask_mode_keeps_a_placeholder_and_is_still_idempotent() -> None:
    masked = get("articles").apply("The cat sat on a mat.", mode="mask")
    assert masked == f"{MASK_TOKEN} cat sat on {MASK_TOKEN} mat."
    assert get("articles").apply(masked, mode="mask") == masked


def test_noop_is_the_identity_and_is_registered() -> None:
    text = "The cat did not sit on a mat."
    assert get(NOOP_ID).apply(text) == text
    assert get(NOOP_ID).kind == "noop"


def test_available_excludes_the_control_by_default() -> None:
    assert NOOP_ID not in interventions.available()
    assert NOOP_ID in interventions.available(include_noop=True)


def test_registry_has_exactly_the_six_shipped_categories() -> None:
    assert set(ALL_IDS) == {
        "articles",
        "negation",
        "pronouns",
        "temporal",
        "exception-language",
        "semantic-redundancy",
    }


@pytest.mark.parametrize("intervention_id", [*ALL_IDS, NOOP_ID])
def test_spec_is_cxs_shaped(intervention_id: str) -> None:
    spec = get(intervention_id).to_spec()
    assert spec["id"] == intervention_id
    assert spec["kind"] in {"remove", "replace", "reorder", "noop"}
    assert spec["deterministic"] is True
    assert spec["description"]
    assert spec["implementation"].startswith("stopbench.interventions.")


def test_only_articles_declares_a_replication_target() -> None:
    """A target is a claim that somebody published a number. Only one of ours has."""
    assert get("articles").replication_target == pytest.approx(0.01)
    assert "2502.15007" in (get("articles").replication_target_source or "")
    for name in ALL_IDS:
        if name != "articles":
            assert get(name).replication_target is None, name


def test_the_replication_target_travels_in_the_cxs_spec() -> None:
    """So a report rebuilt from raw trials months later still knows what the arm was
    trying to detect, and can still say it failed to."""
    spec = get("articles").to_spec()
    assert spec["replication_target"] == pytest.approx(0.01)
    assert "arXiv" in str(spec["replication_target_source"])
    assert "replication_target" not in get("negation").to_spec()


def test_unknown_intervention_names_the_alternatives() -> None:
    with pytest.raises(KeyError, match="articles"):
        get("subjunctive-mood")


def test_resolve_all_expands_to_every_implemented_intervention() -> None:
    assert [i.id for i in interventions.resolve("all")] == ALL_IDS
    assert [i.id for i in interventions.resolve("negation, articles")] == ["negation", "articles"]


def test_word_list_digest_is_stable_and_hex() -> None:
    digest = interventions.word_list_digest("negation")
    assert len(digest) == 64
    assert digest == interventions.word_list_digest("negation")


def test_yaml_boolean_trap_is_rejected_loudly(tmp_path, monkeypatch) -> None:
    """An unquoted `no` in a word list must raise, not silently vanish."""
    from stopbench.interventions import lexical

    bad = "id: broken\ndescription: x\nselector: {type: t, value: v}\nwords:\n  - no\n"
    target = tmp_path / "broken.yaml"
    target.write_text(bad, encoding="utf-8")

    class _Files:
        def joinpath(self, name: str):
            return target

    monkeypatch.setattr(lexical.resources, "files", lambda _package: _Files())
    with pytest.raises(ValueError, match="quote the word"):
        lexical.load_lexical("broken")
