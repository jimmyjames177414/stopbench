---
title: "Implement the `discourse-markers` intervention"
labels: good-first-issue, intervention, unclaimed
---

# Implement the `discourse-markers` intervention

**Prior art: none found** for discourse markers as an isolated ablation class. Discourse
connectives are well studied in linguistics and in discourse parsing; deleting them from a
prompt and measuring task accuracy is not.

## Why it is interesting

Discourse markers are the strongest candidate in the roadmap for a category that is
genuinely free. They signal how clauses relate without adding propositional content, and a
sufficiently good reader should recover the relation from the clauses themselves. If
deleting them costs nothing, that is a directly actionable finding for anyone trying to
shrink a system prompt. If it costs a lot, that is more interesting still.

Either result is publishable-in-a-blog-post useful, which is rare for a null.

## The rule

Delete discourse markers and connectives that signal relation rather than content.

Additive: `also`, `moreover`, `furthermore`, `in addition`, `besides`, `similarly`, `too`.

Contrastive: `however`, `nevertheless`, `nonetheless`, `conversely`, `on the other hand`,
`in contrast`, `by contrast`, `even so`, `that said`.

Causal / consequential: `therefore`, `thus`, `hence`, `consequently`, `as a result`,
`accordingly`, `so`.

Sequencing: `first`, `firstly`, `second`, `next`, `finally`, `lastly`, `in conclusion`,
`to summarise`, `in short`.

Framing: `basically`, `essentially`, `actually`, `in fact`, `of course`, `note that`,
`importantly`, `crucially`, `remember`.

## Decisions the contributor has to make, and document

- **Overlap with `temporal`.** `finally`, `first`, `next` are in both lists. Declare it.
  These words are sequencing markers in an instruction and temporal markers in a
  narrative, and the current datasets contain both registers.
- **Overlap with `exception-language`.** `besides` is in both. Declare it.
- **`so`.** A discourse marker (*so, return the JSON*) and a conjunction (*it was late so
  he left*) and an intensifier (*so late*). Suggested treatment: exclude bare `so` and
  document the exclusion, since including it would make this arm partly a conjunction arm.
- **`note that` / `importantly` / `crucially`.** These are the ones agent authors sprinkle
  through a rules file precisely because they believe the markers do something. Whether
  they do is the question. Include them, and say in the docs that they are the interesting
  subset.
- **Sentence-initial position.** Most of these appear at the start of a sentence followed
  by a comma. The shared repair handles the orphan comma and the capital promotion; assert
  both.

## Adversarial cases the tests must cover

| Input | Must produce / note |
|---|---|
| `However, the file was late.` | `File was late.` - comma and capital both repaired |
| `Note that the count must be an integer.` | framing marker, sentence-initial |
| `He arrived first and left last.` | `first` as an ordinal, not a marker - document it |
| `The report is, in fact, late.` | mid-sentence, two commas collapsing to one |
| `Finally, stop.` | overlap with `temporal` |
| Code fences, URLs, tables | as for every intervention |

## A note on the data

The shipped instruction frames contain few discourse markers, so this arm will be close to
a no-op on the current datasets. As with `politeness`, contributing items whose
instructions carry markers is the second half of this issue, and taking only the first half
is fine as long as you say so.

## Done when

- The intervention exists, overlaps declared in every affected docs section.
- The comma-and-capital repair is asserted by a test rather than assumed.
- `uv run pytest -m "not live"` green, `ruff` and `mypy --strict` clean.
