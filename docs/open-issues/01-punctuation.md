---
title: "Implement the `punctuation` intervention"
labels: good-first-issue, intervention
---

# Implement the `punctuation` intervention

**Prior art: yes.** LLM-Microscope ([arXiv:2502.15007](https://arxiv.org/abs/2502.15007))
removed punctuation and measured it on MMLU and BABILong-4k. This is a **second
replication control** alongside `articles`, and the issue should say so rather than
implying novelty.

## The rule

Delete punctuation marks from the ablated text, leaving words and whitespace.

Delete: `. , ; : ! ? " ' ( ) [ ] { } - – — / …`

Do **not** delete:

- anything inside a fenced code block, inline code, a URL or an email address (the shared
  protection layer already handles this, but assert it),
- the apostrophe inside a contraction (`don't` must not become `dont`; a separate arm can
  test that),
- the hyphen inside a hyphenated word (`walk-in`, `out-of-print`), because removing it
  joins two words into one token and that is a different intervention,
- the pipes and dashes that make a Markdown table a table.

That last exclusion list is the whole difficulty of this category, which is why it is not
as trivial as "strip `string.punctuation`".

## Where it does not fit the existing machinery

`LexicalIntervention` operates on word tokens and cannot express "delete this character".
You will need a new class in `src/stopbench/interventions/`, probably operating on the
protected text with a character-class regex plus the exclusions above, and reusing
`textops.repair` afterwards.

Consider whether `--mode mask` means anything here. Our view is that it does not and the
class should set `supports_mask = False`, but argue the other way if you disagree.

## Adversarial cases the tests must cover

| Input | Must produce |
|---|---|
| `Don't stop.` | `Don't stop` (apostrophe kept, full stop gone) |
| `The walk-in clinic.` | `The walk-in clinic` |
| `See https://example.com/a.b, then stop.` | URL untouched |
| ``Set `a.b = 1;` first.`` | inline code untouched |
| ` ```py\nx = {"a": 1}\n``` ` | fence untouched |
| `\| a \| b \|\n\| --- \| --- \|` | table structure intact |
| `Hello... world?!` | `Hello world` with sane spacing |

Plus the parametrised suites: idempotency (over the adversarial corpus **and** all 250
shipped items), code-fence safety, never-lengthens.

## Done when

- `stopbench apply punctuation --text "..."` behaves as documented.
- A section exists in `docs/interventions.md` with a "decisions worth arguing with" list.
- `uv run pytest -m "not live"` is green, `ruff` and `mypy --strict` are clean.
- The README's replication-control paragraph mentions punctuation alongside articles.
