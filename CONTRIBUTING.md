# Contributing to Lighthouse

A submission answers one question or delivers one construction. A person takes responsibility for the claim and a different person decides whether to merge it. Code, documentation, PRs and manuscripts are written in English.

## Who does what?

| Participant | Responsibilities |
| --- | --- |
| Everyone | Preserve the goal, use attributable inputs, publish reproducible methods, record failures and respect the budget. |
| Author | Define success, decide whether data may be shared, inspect programs, disclose assistance and stand behind every claim. |
| Coding assistant | Follow [AGENTS.md](AGENTS.md), keep evidence with its task, report tool usage and return the manuscript for review. |
| Reviewer | Inspect the criterion, check inputs against sources, replay evidence and independently examine the most consequential result. |
| Maintainer | Resolve scientific and engineering objections before integration. Keep research and framework changes separate. |

## Changing the framework

Start with the behavior that should emerge. Check whether an existing rule or the removal of a constraint already produces it. Prefer a small reusable rule and describe its interaction with at least one existing constraint. Show a case where it could fail. If the behavior needs explicit enforcement, explain why. This applies to framework design. Contributors retain control over the methods used in individual studies. See [coordination and evidence](docs/coordination.md).

## Bring your own assistant

Work from the repository root. [Codex](https://developers.openai.com/codex/guides/agents-md/) reads `AGENTS.md`. [Claude Code](https://code.claude.com/docs/en/memory) imports it through `CLAUDE.md` and [Gemini CLI](https://geminicli.com/docs/cli/gemini-md/) through `GEMINI.md`. Other assistants can read the same instructions explicitly. Check that the assistant understands the mode and the review boundary before delegating work.

A useful first request is “Read AGENTS.md and CONTRIBUTING.md. Inspect the source of my question. Propose a falsifiable test, a separate review method and a spending limit. Flag any missing permission or evidence before running anything.”

The checkout includes a project skill in both supported discovery paths. Codex and Gemini CLI read `.agents/skills/lighthouse`. Claude Code reads `.claude/skills/lighthouse`. Keep both SKILL.md files identical. A contributor in another project can install the same workflow with `lighthouse skill --install .`.

A coding assistant can write or audit programs using its own session. That session is outside Lighthouse accounting. Local Python studies need no model account. The engine can separately use an approved API or an explicit [subscription budget](docs/subscriptions.md). Keep keys, absolute account readings and private traces out of the repository. Disclose other activity that may have affected reported consumption.

## Branch and input

Use `build/<slug>` for a specified deliverable or `research/<slug>` for a question that calls for alternative hypotheses. Use a lowercase hyphenated slug and keep all changes under `problems/<slug>/`. Framework work belongs on a feature or fix branch with tests and its own PR.

The commands assume a checkout with the upstream main branch on `origin`. In a fork, fetch the upstream repository's main branch, use that ref as the base and push to your fork. Set `MODE`, `SLUG`, `HEAD_REPO` (the owner/repository of your branch) and `TITLE` in your shell.

```sh
git fetch origin main
git switch -c "$MODE/$SLUG" origin/main
D="problems/$SLUG"
mkdir -p "$D"
```

Write `problem.json` with `problem`, `success`, optional `data` and an optional fixed `contract`. Document data owner, stable URL, version, observation dates, extraction and exclusions. Publish only material you have permission to share. An executable check must use the answer and must not contain a preselected result.

## Run one path

**Local programs.** Supply a fixed rule and separate `adversary.py`, `builder.py` and `reviewer.py` programs. Research adds `hypothesizer.py`. Use a different algorithm for review. See the [role and file protocol](docs/protocol.md). Review all code and dependencies before running it.

```sh
python -m lighthouse study "$D" --mode "$MODE" --out "$D/results"
```

**Model-driven investigation or construction.** Select an approved provider, model allowlist and limits in a private configuration file. This path can delegate subcases and search for executable rules.

```sh
python -m lighthouse run "$D/problem.json" --config "$CONFIG" --mode "$MODE" --out "$D/results"
```

Use a fresh output directory for each run. Inspect the exit status before continuing. For verified or conditional results, run `python -m lighthouse replay "$D/problem.json" "$D/results"`. A conditional result needs inspection of the rule before a separate pinned run. Include a concrete adversarial check in any successful submission. For an unresolved result, document the stopping condition. Operational errors must be corrected before submission.

## Prepare the manuscript and human review

Disclose imported archives and counterexamples, decisions on disputed cases and any reuse. Check the source of each transferred witness and review the regression inventory before publishing. State which predictions were tested separately and which claims remain assumptions.

Inspect the [task tree and conversation history](docs/observability.md) locally. Keep `.lighthouse/` out of the PR. Check `tree.json`, the task reports and any excerpts for sensitive material. For a claim of prior consensus, inspect both sources, their independence, the scope of the claim and the review rationale. Disclose web queries and external costs in aggregate.

Write `analysis.md` with a title and level-two headings `Abstract`, `Method`, `Results`, `Limitations` and `Sources`. Include the practical implication, testable prediction, negative evidence and scope. Explain what the certificate covers and what needs a fresh calculation. Disclose any local assistant or model use outside the ledger. Inspect every generated attachment. Files excluded by Git ignore rules need particular scrutiny. Never force-add sensitive evidence.

```sh
python -m lighthouse paper "$D" --out "$D/REPORT.md"
git add -- "$D"
git diff --cached --stat
git commit -m "$TITLE"
python -m lighthouse.submission --base origin/main
BODY=$(mktemp)
python -m lighthouse pr "$D" --repo "$HEAD_REPO" > "$BODY"
```

Read the generated PR body, add a specific question and check all links against the commit you will push. Rebuild stale reports and regenerate the PR body after changing the revision. A long submission can link the complete index from the PR. The local check inspects the branch, scope, committed evidence and manuscript. It cannot grant peer approval or enforce GitHub branch protection.

```sh
git push --set-upstream origin "$MODE/$SLUG"
gh pr create --repo FranciscoJBL/lighthouse --base main --title "$TITLE" --body-file "$BODY"
```

For a fork, specify `--head YOUR_ACCOUNT:BRANCH` in the PR command. Send the report to the requester. Leave the PR open for a human reviewer and do not enable automatic merging.
