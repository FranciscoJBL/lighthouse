# Proposing research

One question belongs to one branch, one directory and one pull request. A human decides whether to integrate the result. Framework maintenance belongs in a separate change.

1. Fetch main and create `research/<slug>` from the current upstream main. Use a lowercase, hyphenated slug. Keep every study file under `problems/<slug>/`.
2. State the decision, scope and falsifiable criterion in `problem.json`. Record the data owner, stable URL, version, observation period, transcription or extraction procedure and exclusions. Confirm that the material can be published.
3. Implement `adversary.py`, `builder.py` and `reviewer.py` as separate programs. Use a different method for review. Return JSON over standard output. Inspect [the program interface](lighthouse/study.py). The adversary must provide at least one concrete challenge. Do not embed an expected answer in the predicate.
4. Run the computation and preserve its complete results. Examine discrepancies, quantify sensitivity and document negative findings. Write `analysis.md` in English with a title and sections named Abstract, Method, Results, Limitations and Sources. Include a clear boundary between what is certified and what depends on external evidence.
5. Generate the publication manuscript, inspect it, commit the branch and run the submission check. The check verifies branch scope, input, evidence, program fingerprints and manuscript consistency. It cannot evaluate scientific novelty or authorize publication.
6. Push the branch and open a non-draft PR against main. Include the finding in the title, link the manuscript, give the independent method and strongest caveat, and invite a specific review decision. Do not merge your own study. Supply a readable copy of the report to the requester.

## Command sequence

Set SLUG, QUESTION and SUMMARY to the research slug, a plain-language title and the path of a prepared English PR description outside the study. Run from the repository root. Use a fresh output path for a rerun. Review all code before executing it.

```sh
git fetch origin main
git switch -c "research/$SLUG" origin/main
D="problems/$SLUG"
mkdir -p "$D"
# Prepare the input, sources, independent programs and analysis.
python -m lighthouse study "$D" --out "$D/results"
python -m lighthouse replay "$D/problem.json" "$D/results"
python -m lighthouse paper "$D" --out "$D/REPORT.md"
git add "$D"
git commit -m "$QUESTION"
python -m lighthouse.submission
git push --set-upstream origin "research/$SLUG"
gh pr create --base main --head "research/$SLUG" --title "$QUESTION" --body-file "$SUMMARY"
```

The submission check is local. Repository owners can additionally require review under their GitHub branch rules. Do not run unreviewed programs automatically on a privileged runner.
