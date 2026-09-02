---
title: "Implement the `politeness` intervention"
labels: good-first-issue, intervention
---

# Implement the `politeness` intervention

**Prior art: partly.** Politeness effects on LLM output have been studied in the
prompt-sensitivity literature, usually as a *style* variable (polite vs rude vs neutral
rewrites) rather than as a *deletion*. Deleting politeness markers while leaving the
propositional content alone is the version nobody has isolated. Cite the style literature;
do not claim the category is untouched.

## The rule

Delete politeness markers and softeners that carry no propositional content.

Words and phrases to start from:

    please, kindly, thanks, thank you, cheers, sorry, excuse me, if you would,
    if you could, would you mind, i would appreciate it if, be so kind as to,
    if possible, at your convenience, feel free to, no rush

Keep the imperative or request that remains: *Please return the JSON object* becomes
*Return the JSON object*, which must still be a well-formed instruction.

## Decisions the contributor has to make, and document

- **`could you` / `can you`.** Deleting these turns a question into an imperative and
  changes the speech act. Our suggestion is to include them and say so loudly, because a
  polite request and a bare command are exactly the contrast this category is about. Argue
  the other way if you prefer, but write down which you chose.
- **`sorry`.** In *sorry, I cannot help* it is politeness; in *sorry about the delay* it
  is propositional. Whole-word deletion cannot tell them apart. State the false-positive
  rate you accept.
- **Capitalisation repair.** *Please return the object.* must become *Return the object.*,
  not *return the object.* The shared machinery does this; assert it.

## Adversarial cases the tests must cover

| Input | Must produce |
|---|---|
| `Please return the JSON object.` | `Return the JSON object.` |
| `Thank you for reading, and please stop.` | politeness gone, `reading` and `stop` intact |
| `Thanks Ltd. filed the report.` | a company called `Thanks Ltd.` is a false positive - document it |
| ``Run `please --dry-run` first.`` | inline code untouched |

## Where the data is thin

None of the 250 shipped items contain politeness markers, so a run of this arm on the
current datasets will be a near-exact no-op with a zero-width interval. That is a correct
result and a useless one.

**This issue is therefore two contributions**, and taking only the first is fine:

1. the intervention plus tests,
2. a set of dataset items whose instructions carry politeness markers, with a
   `PROVENANCE.md` written to the same standard as the shipped ones.

Say in the docs section which of the two you did.
