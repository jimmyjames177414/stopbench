# The offline demo, and exactly what its numbers mean

The demo runs with no API key, no network and no model. It exists to prove the
**pipeline** works: that an intervention is applied to one side of a prompt, that a
control arm is run alongside it, that the paired difference is computed with an interval,
a p-value, a Holm adjustment and a minimum detectable effect, and that the whole thing
lands on disk in the CXS layout.

**It proves nothing whatsoever about any language model**, and this page exists so that
nobody can mistake it for a result.

## What produced the responses

`examples/cassettes/*.jsonl` are recordings of `stopbench.providers.MockProvider`, a
deterministic toy. Every cassette's first line is a header declaring
`"origin": "synthetic"` and carrying this warning:

> These responses were produced by a deterministic toy, not by a language model. Any
> number derived from them describes this fixture and must never be presented as a model
> result.

`CassetteProvider` refuses to load a cassette that does not declare its origin, and
refuses to generate anything on a miss.

## The toy's decision rules, in full

### Boolean QA

1. Split the user message into passage and question.
2. Take the question's content words (everything outside a small function-word list, with
   a trailing `s` stripped).
3. Score each passage sentence by how many content words it shares with the question. A
   sentence whose first word is a pronoun (`It`, `They`, `She`, ...) inherits the previous
   sentence's content words first - a crude coreference step, without which the toy always
   picks the sentence that names the subject rather than the one carrying the answer.
4. Answer `no` if the best-scoring sentence contains a negation marker, else `yes`.
5. Flip the answer on about 8% of calls, chosen by a seeded hash of the prompt and the
   repeat index.

### Structured output

1. Read the required keys out of the instruction (anything in single quotes) and each
   key's type from the type word following its last mention.
2. Emit an object with canned values of those types; any integer field takes the first
   number appearing in the note.
3. Wrap the object in a code fence **unless** the instruction contains a sentence that both
   mentions a fence and negates.
4. On about 8% of calls, emit an apology instead.

The 8% flip exists so that repeats have something to vary over. Without it every
confidence interval in the demo would be zero-width, which would make the statistics
look impressive and mean nothing.

## Reading the demo table honestly

The table in the README shows four things worth naming, and every one of them is a
property of the fixture:

**`negation@context` is large on `qa-boolean` (about -24pp).** The toy's answer is
determined by whether it sees a negation marker. Delete the markers and it answers `yes`
to everything. Seventy-five of the 150 items carry a marker, and 55 of those have the
answer `no`, so the ceiling loss is bounded by the dataset design rather than by anything
the toy knows.

**`pronouns@context` is moderate (about -11pp), which is not obvious.** Deleting pronouns
removes the `It`/`They` that the crude coreference step keys on, so the toy starts picking
the wrong sentence. This is a genuine mechanism inside the fixture, not noise - and it is
a decent illustration of *why* someone might care about the category. It is still not
evidence about a model.

**`negation@instruction` is enormous on `instruct-format` (about -92pp).** Deleting the
negation from *Do not wrap the reply in a code fence* leaves *Do wrap the reply in a code
fence*. The toy complies, and the strict scorer marks a fenced response wrong. A
genuinely instruction-following model would plausibly do the same thing, which makes this
cell less silly than it first looks - but it is still the fixture's behaviour, measured.

**`semantic-redundancy@context` is exactly zero with a zero-width interval.** The
`qa-boolean` passages contain no restated sentences, so that arm's prompts are
byte-identical to the control's. A zero-width interval is the correct report for "these
were the same prompts", and it is a useful thing to be able to recognise. Its MDE reads
`n/a`, not zero: a run without spread cannot say how small an effect it would have seen.

## The crossover

On `qa-boolean` the only large effect is on the **context** side. On `instruct-format` it
is on the **instruction** side. That crossover is the instruction-vs-context comparison
working end to end, on a fixture whose mechanism is fully documented, which is what makes
it a demonstration of the machinery rather than a finding.

## Reproducing it

```bash
uv run stopbench run --dataset qa-boolean --interventions all \
    --sides instruction,context --repeats 3 \
    --provider cassette --cassette examples/cassettes/qa-boolean.jsonl \
    --model mock --no-cache --quiet --out results/_scratch/qa
```

Same again with `--dataset instruct-format` and the other cassette. Byte-identical output
every time: the cassette is a fixed file and the bootstrap is seeded.

## Re-recording

After changing the mock, an intervention, or a dataset:

```bash
python examples/record_cassette.py
```

Then re-run the demo and paste its real output into the README. Never hand-edit a cassette
and never hand-edit a results table.
