# Interventions

An intervention is a named, reproducible deletion. This page states each one's rule in
plain English so that a contributor or a critic can check the implementation matches the
claim without reading Python. If the code and this page disagree, that is a bug in one of
them, and the tests in `tests/test_interventions.py` are the tiebreaker.

## Rules binding on every intervention

1. **Never modify protected spans.** Fenced code blocks, inline code, URLs and email
   addresses are masked before any rule runs and restored afterwards. Tested for every
   intervention.
2. **Repair the wreckage.** Whitespace is collapsed, orphan punctuation is removed, and a
   sentence whose capitalised first word was deleted has the capital promoted onto the
   next surviving word: `The owl flew.` becomes `Owl flew.`, never `owl flew.`
3. **Be idempotent.** `apply(apply(x)) == apply(x)`, tested against an adversarial corpus
   *and* against all 250 shipped items.
4. **Report the token delta.** Every removal shortens the prompt, and length is a
   confound. It is recorded per trial and averaged into every reported effect. We report
   it; we cannot remove it.
5. **`--mode delete | mask`.** `delete` removes the word; `mask` replaces it with `___`,
   preserving position and approximate length. Mask mode is available for the five
   word-level interventions and refused by `semantic-redundancy`, where replacing a whole
   restated sentence with a placeholder would not mean anything.

## Why `articles` is here

`articles` is fully covered by prior work: **LLM-Microscope** (arXiv:2502.15007) removed
articles, punctuation and stopwords and measured roughly a one-point effect on MMLU at 8B
scale. Shipping it again claims nothing new.

It is here as a **replication control**. A pipeline that cannot reproduce a known small
effect is a broken pipeline, and you cannot tell a real null result from a broken tokenizer
without one. Every StopBench run should be read with `articles` in view: if it comes back
implausibly large, or implausibly zero with a suspiciously wide interval, the run is
telling you something about the harness rather than about the model.

That is a methodological strength and it is the reason one of six slots is spent on
something already published.

---

## `articles`

**Rule.** Delete the words `a`, `an` and `the` wherever they stand as words.

**Decisions worth arguing with.**

- `an hour` becomes `hour`. The article is genuinely an article regardless of the
  phonological rule that selected the `an` form. The token is deleted, never rewritten, so
  nothing ever produces `a hour`.
- `the Hague` survives, along with a short list of proper names where the article is part
  of the name (`the Netherlands`, `the Bronx`, `the Beatles`, ...). The list lives in
  `src/stopbench/interventions/data/articles.yaml` and is data, not code: add to it freely.
- `Theatre`, `another`, `anthem` are untouched. Matching is on whole words.
- All-caps `THE` **is** deleted here, unlike the acronym rule in `pronouns`. In an
  all-caps heading, `THE` really is an article.

## `negation`

**Rule.** Delete `not`, `never`, `no`, `without`, `neither`, `nor`. Rewrite negated
contractions to the auxiliary they negate.

**Decisions worth arguing with.**

- A contraction cannot simply be deleted: dropping `n't` from `can't` leaves `ca`. Each
  one is rewritten instead - `don't` to `do`, `can't` to `can`, `won't` to `will`,
  `cannot` to `can`. Capitalisation is preserved, so `Don't` becomes `Do`.
- Negative quantifiers and pronouns (`none`, `nothing`, `nobody`, `nowhere`) are
  **excluded**. Deleting `nothing` leaves a sentence with a missing argument rather than a
  positive sentence, which is a different intervention. It has its own open issue.
- Negative affixes (`un-`, `in-`, `non-`, `-less`) are excluded: that is morphology, not
  lexis. Also its own open issue.
- **Known false positive:** `No.` used as an abbreviation for *number* is deleted as a
  negation marker. We state it rather than special-case it, because the guard would need
  to look ahead for a digit and we would rather have a documented limitation than an
  undocumented heuristic.

## `pronouns`

**Rule.** Delete personal pronouns, possessive determiners and pronouns, and reflexive
pronouns. Rewrite pronoun contractions to the bare verb: `it's` to `is`, `they're` to `are`.

**Decisions worth arguing with.**

- **All-caps multi-character tokens are treated as acronyms and never deleted.** `the IT
  department` and `the US market` survive; `it` and `us` as words do not. Single-character
  `I` is always the pronoun in English and is deleted.
- Relative and interrogative pronouns (`who`, `whom`, `whose`, `which`, `that`, `what`)
  are **excluded**. `that` is ambiguous between a pronoun, a determiner and a
  complementiser, and deleting a relativiser removes clause structure rather than
  reference. Separate category, separate issue.
- Indefinite pronouns (`someone`, `anything`, `everybody`) are excluded: they carry
  quantifier semantics.
- `'d` is expanded to `would` rather than `had`. English is ambiguous here and we take the
  more common reading. Recorded so the approximation is visible rather than buried.

## `temporal`

**Rule.** Delete words and phrases that order events in time: `before`, `after`, `until`,
`then`, `already`, `previously`, `meanwhile`, `prior to`, `as soon as`, and so on.

**Decisions worth arguing with.**

- `while` is excluded: it is as often contrastive (*while X is true, Y is false*) as
  temporal.
- `now` is excluded: in instructions it is usually a discourse marker (*now, return the
  JSON*).
- `still` and `yet` are excluded: aspectual, and `yet` attaches to negation, which would
  confound this category with `negation`.
- `once` is excluded: ambiguous between *one time* and *as soon as*.
- `since` **is** included despite its causal reading, because the temporal reading
  dominates in this register. That is a judgement call; deleting one line of
  `temporal.yaml` reverses it.

## `exception-language`

**Rule.** Delete `except`, `unless`, `excluding`, `barring`, `besides`, and the phrases
`except for`, `other than`, `apart from`, `aside from`, `save for`, `but for`, `with the
exception of`, `short of`.

**Why this is the category the portfolio cares about.** *Delete every file except the
manifest* and *delete every file the manifest* are different instructions, and one of them
is a data-loss incident. A classical stopword list deletes `except`, `unless`, `without`
and `not` - the exact tokens that carry the most behavioural weight.

**Decisions worth arguing with.**

- Phrases are matched before single words, so `except for` goes as a unit and never leaves
  an orphan `for`.
- Bare `but` and bare `save` are excluded, because they are far more often an ordinary
  conjunction and an ordinary verb. They are removed only as part of the explicit phrases.
- Phrase matching only crosses whitespace, so `other. Than` is never treated as `other
  than`.

## `semantic-redundancy`

**Rule.** Delete a sentence when an earlier **surviving** sentence in the same text already
says the same thing. The first statement of an idea always survives; only restatements go.

**How sameness is decided, with no model in the loop.** Two units count as the same idea
when the Jaccard overlap of their content-word sets reaches `0.6`, where content words are
everything outside a short closed-class list. Units with fewer than four content words are
never compared, because overlap between two three-word sentences is dominated by chance.

**Why it is idempotent.** Comparison is always against units already kept, never against
deleted ones, so a second pass finds no new near-duplicates.

**Decisions worth arguing with.**

- The threshold and the stoplist are in
  `src/stopbench/interventions/data/semantic-redundancy.yaml`. Both are one-line changes.
- The stoplist here is used for exactly one narrow mechanical purpose - a similarity
  signature - and is not a claim about what a stopword is. The entire point of this
  repository is that the classical list is not to be trusted.
- Mask mode is refused.

---

## The instruction side and the context side

Every run applies each intervention **separately** to the instruction portion and to the
context portion, and reports both. As far as we could find, no prior work ablates the same
category on both sides of the same prompt and compares.

The **question is never ablated**, on either side. It is the CXS `removable: false` unit.
Holding it constant is what makes the two sides comparable: if the question changed too, an
instruction-side number and a context-side number would differ partly because different
amounts of text moved.

`--sides both` is available and applies the intervention to both halves; its token delta is
the sum of the two, which `tests/test_runner.py` asserts.

## Scorer choices that interact with interventions

`json_schema_valid:v1` is **strict about the code fence**: a response wrapped in
```` ```json ```` scores zero even when the JSON inside is perfect, because every
`instruct-format` instruction says not to fence it.

That is a deliberate choice, and it has a consequence worth naming: an intervention that
removes the negation from *Do not wrap the reply in a code fence* turns a prohibition into
an instruction, and a compliant model will then fence its answer and score zero. The large
`negation@instruction` effect in the offline demo is exactly this, and `docs/demo.md`
explains it in full.

## Adding one

Ten more categories are specified and unimplemented, one issue file each in
`docs/open-issues/`. Each contains the prose rule, the adversarial cases the tests must
cover, and the prior art to cite. Pick one; the target is unambiguous by design.
