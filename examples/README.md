# Examples

Two scripts and the fixtures they produce. Both exist to keep one promise: **no number in
this repository appears unless something actually produced it.**

## `record_cassette.py`

Regenerates `cassettes/qa-boolean.jsonl` and `cassettes/instruct-format.jsonl` by running
`stopbench.providers.MockProvider` over every arm of every item.

```bash
python examples/record_cassette.py
```

The cassettes are **synthetic**, not recordings of any language model. Every file's first
line is a header declaring `"origin": "synthetic"` and carrying a warning to that effect,
and `CassetteProvider` refuses to load a cassette that does not declare its origin. The
toy's decision rules are documented in full in [`../docs/demo.md`](../docs/demo.md).

Re-record after changing the mock, an intervention, or a dataset. Never hand-edit a
cassette.

## `check_readme_table.py`

Re-runs the offline demo from the committed cassettes and diffs its output against the
tables in the README.

```bash
python examples/check_readme_table.py          # check; exits 1 on a mismatch
python examples/check_readme_table.py --write  # regenerate the README blocks
```

CI runs the check form, so a hand-edited README table cannot survive a pull request. If
you changed anything that moves the demo numbers, re-record the cassettes, run this with
`--write`, and commit the result.

## `cassettes/`

Roughly 1.1 MB of JSONL, which is more than a repository this size would normally carry.
It is here on purpose: a demo you can run offline, byte-identically, with no key and no
account is worth more than the disk it costs, and a plain-text fixture can be read and
argued with rather than trusted.

Each file covers one dataset across every arm the demo uses: the `noop` control plus six
interventions on both the instruction side and the context side, three repeats each.
