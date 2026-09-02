# Pre-written issues

Ten linguistic categories are specified here and not implemented. Each file is a complete
issue: the prose rule, the words to start from, the adversarial cases its tests must
cover, the prior art to cite, and what "done" means.

They live as files rather than as GitHub issues so that the specification is versioned
alongside the code it describes, and so a fork gets them too. Copy one into a GitHub issue
verbatim if you prefer working that way.

| File | Category | Covered by prior work? |
|---|---|---|
| [01-punctuation.md](01-punctuation.md) | Punctuation | **Yes** - LLM-Microscope. Replication control. |
| [02-stopwords-classical.md](02-stopwords-classical.md) | The classical NLTK stopword list, as a single arm | **Yes** - LLM-Microscope |
| [03-politeness.md](03-politeness.md) | Politeness markers | Partly |
| [04-modals.md](04-modals.md) | Modal verbs | Partly |
| [05-prepositions.md](05-prepositions.md) | Prepositions as an isolated class | **No** |
| [06-conjunctions.md](06-conjunctions.md) | Coordinating and subordinating conjunctions | **No** |
| [07-quantifiers.md](07-quantifiers.md) | Quantifiers and negative pronouns | **No** |
| [08-discourse-markers.md](08-discourse-markers.md) | Discourse markers | **No** |
| [09-hedging.md](09-hedging.md) | Hedges and epistemic markers | **No** |
| [10-case-and-whitespace.md](10-case-and-whitespace.md) | Casing and whitespace normalisation | Partly - FormatSpread |
| [11-grow-qa-boolean.md](11-grow-qa-boolean.md) | **`help-wanted`:** grow the dataset until the `articles` replication control can resolve 1 pp | n/a |

Issue 11 is not a new category and is the most consequential item on this page: at
v0.1 the `articles` replication control **cannot resolve the effect it exists to
reproduce**, so the pipeline is unvalidated against any known external number. Read it
before deciding what to work on.

## What every one of them needs

Read [`docs/interventions.md`](../interventions.md) first: the four binding rules apply to
every new intervention without exception.

1. **A YAML word list** in `src/stopbench/interventions/data/<id>.yaml`, registered in
   `_LEXICAL_IDS` in `src/stopbench/interventions/__init__.py`. Most of these need no new
   Python at all - `LexicalIntervention` already handles words, multi-word phrases,
   replacements and protected phrases.
2. **A section in `docs/interventions.md`** stating the rule in plain English, with a
   "decisions worth arguing with" list. If you excluded a word, say which and why. That
   list is the most valuable part of the contribution: it is what lets a critic check the
   implementation against the claim.
3. **Tests in `tests/test_interventions.py`**. The parametrised suites (idempotency,
   code-fence safety, URL safety, Markdown tables, empty input, never-lengthens) pick up a
   new id automatically. Add the category's own correctness cases and its adversarial
   cases by hand.
4. **A `PROVENANCE` note if you add data.** New dataset items need the same honesty
   treatment as the shipped ones.

## What "done" is not

- Do not add a category that makes a number move without documenting *why* it moves.
- Do not widen a word list to make an effect bigger. The word list is the claim.
- Do not add a stub. An admitted gap is better than a category that looks implemented and
  is not: see `README.md`, "Not built yet".

## Bigger pieces

Also wanted, and larger than one category:

- **A new task family.** Reasoning, coding, RAG, summarisation, planning, tool selection.
  It needs a deterministic scorer or a defensible one; we do not want an LLM judge whose
  own sensitivity to deleted function words is unmeasured.
- **Non-English datasets.** The whole question changes shape in a language with case
  marking or without articles, and that is interesting rather than an inconvenience.
- **A leaderboard site** built from the committed `results/` directories.
- **A variance analysis of `qa-boolean`.** Required N scales with `sd**2`, so reducing
  per-item noise is worth as much as adding items. See issue 11.
- **LLM-judge scoring with confound controls**, if you can design the controls.
