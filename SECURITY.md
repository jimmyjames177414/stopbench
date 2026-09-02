# Security policy

## Supported versions

`0.x` is pre-1.0 and only the latest release is supported. There are no backports.

## Reporting a vulnerability

Use GitHub's [private vulnerability
reporting](https://github.com/jimmyjames177414/stopbench/security/advisories/new) on this
repository. Please do not open a public issue for anything exploitable.

Expect an acknowledgement within a week. This is a small project maintained in spare time;
if you need a faster response than that, say so in the report and it will be prioritised
accordingly.

## What is in scope

StopBench is a command-line tool that reads local files and posts to an HTTP endpoint you
configure. The realistic attack surface is small, and these are the parts of it worth
reporting:

- **Credential leakage.** The API key is read from an environment variable
  (`--api-key-env`, default `STOPBENCH_API_KEY`) and is never accepted as a command-line
  argument, never written to a results directory, never written to the cache, and never
  printed. If you find a path where a key reaches disk or stdout, that is a bug and we
  want to know.
- **Path traversal** through `--out`, `--cache-dir`, `--cassette`, `--data-dir` or a
  dataset name, causing a write outside the directory you named.
- **Unsafe deserialisation.** We use `yaml.safe_load`, never `yaml.load`. A path that
  reaches the unsafe loader is a real finding.
- **Code execution** from a crafted dataset, cassette, results directory or word list.
  None of these formats is meant to be executable and none is `eval`'d.

## What is not in scope

- **The model endpoint you point it at.** StopBench sends prompts to a URL you choose and
  prints what comes back. What that endpoint does is between you and its operator.
- **Prompt injection in dataset content.** Feeding adversarial text to a model is what this
  tool is *for*. If you author dataset items containing instructions aimed at a model, that
  is a normal use of the tool, not a vulnerability in it.
- **Denial of service through a large run.** Use `--dry-run` to see the cost first and
  `--max-calls N` as a hard stop. Spending your own money quickly is a supported feature.
- **Third-party submitted results being wrong.** They are self-reported and
  schema-validated, not independently verified, and the README says so in those words. A
  dishonest submission is a trust problem, not a security vulnerability. Open a normal
  issue and we will look at it in the open.

## A note on secrets in results

A results directory records the model id, the base URL, the parameters and the prompts.
**It does not record your API key**, and there is a test that the cache and the manifest
contain no `Authorization` header. If you point StopBench at an internal endpoint, be aware
that the `base_url` in `manifest.json` names it, and edit it out before submitting a result
publicly.
