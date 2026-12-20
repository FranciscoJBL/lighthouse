# Lighthouse

Lighthouse separates a research question, a proposed answer, an executable criterion and an independent review. A reader can recheck an archived certificate without calling a model.

**Python 3.11+ · MIT · Standard-library core**

[Architecture](docs/architecture.md) · [Submit a study](CONTRIBUTING.md) · [Research proposals](https://github.com/FranciscoJBL/lighthouse/pulls?q=is%3Apr+is%3Aopen) · [Accepted studies](problems/README.md)

## Start with the evidence

A study lives on a dedicated research branch until it passes human review. Check out the branch referenced in its pull request. Replace SLUG with the directory name.

```sh
python -m lighthouse replay problems/SLUG/problem.json problems/SLUG/results
python -m lighthouse paper problems/SLUG
```

Replay rebuilds certificates from a restricted expression and data. It does not invoke the study's Python programs or a model. The second command binds an editorial narrative to checked evidence. To repeat the computation, first inspect the branch's source files and dependencies. The following command executes trusted Python programs and needs a fresh output directory.

```sh
python -m lighthouse study problems/SLUG --out runs/reproduction
```

Use a trusted checkout of the core when inspecting third-party inputs. Program execution is not sandboxed. A study may depend on external packages. The Python core can run directly from the repository or be installed with `python -m pip install .`.

## Model-driven research

Use [the chat configuration](config/chat.json) as a starting point. Set the full endpoint and model allowlist. For Bearer authentication, put the name of an environment variable in `key_env`. Keep credentials outside the repository. The endpoint receives task text, data and relevant intermediate results.

```sh
python -m lighthouse run problem.json --config provider.json --out runs/research
```

Provide a JSON object containing `problem`, `success` and optional `data`. Use an optional `contract` with `kind` set to `python`, a witness description in `format` and a boolean expression in `predicate`. Omit the contract to request discovery. The [protocol](lighthouse/chat.py) defines the roles and response formats. The endpoint must accept non-streaming chat requests with `max_completion_tokens`, return JSON text in `choices[0].message.content` and report prompt and completion counts in `usage`. Set `distinct_reviewer_model` to true to require a separate reviewer model ID.

## Limits and billing

| Limit | Default | Unit |
|---|---:|---|
| max_tokens | 32,000 | Shared input and output allowance per chat run |
| max_output_tokens | 1,024 | Requested output ceiling per call |
| max_subagents | 48 | All role invocations including retries |
| max_subdivisions | 12 | Ordinary parent-child edges across the tree |
| max_depth | 5 | All edges from the root |
| max_meta_depth | 2 | Nested formalization steps |
| max_retries | 2 | Additional attempts per contract and per proof |
| max_parallel | 3 | Concurrent requests or certificate checks |
| verify_seconds | 5 | Timeout per verification process |
| request_seconds | 90 | HTTP socket timeout |

The [ledger](lighthouse/meter.py) reserves serialized request bytes plus 256 tokens for framing and the maximum completion. It then settles against provider usage. Requests in flight share the same allowance. A missing or inconsistent count stops new dispatch. Unknown token totals and charges are null. Zero tokens blocks HTTP before dispatch. Providers can exceed the framing assumption or ignore output ceilings. Use provider enforcement for strict monetary limits.

For estimated USD charges supply a top-level `prices` map keyed by model with numeric `input`, `output` and optional `cached` rates per million tokens. The cached rate defaults to the input rate. Unpriced calls have unknown cost. Study programs declare local computation. Their accounting excludes editorial work, subscriptions, external tools and any network activity outside the built-in client.

## Interpreting an exit code

| Code | State | What was established |
|---:|---|---|
| 0 | verified | A witness satisfied the pinned criterion and passed review |
| 2 | conditional | A witness passed a proposed criterion awaiting semantic approval |
| 3 | unverifiable | Formalization failed or a pinned criterion admitted a confirmed false positive |
| 4 | failed | The construction or review attempts ran out |
| 5 | exhausted | An operational limit prevented completion |
| 6 | error | A protocol, configuration or infrastructure problem interrupted the run |

Unsuccessful runs do not establish mathematical impossibility. A passing certificate applies only to the encoded statement and frozen input. Use `python -m lighthouse pin problem.json runs/research proposed.json` to export a discovered rule for inspection before a separate run.

## Development

Run `python -m unittest discover -s tests -v`. The tests exercise the real compiler, verification subprocess, interpreter, budget ledger and policy checks. Scientific replication belongs in a study branch. Read the [contribution process](CONTRIBUTING.md) for evidence and review requirements.
