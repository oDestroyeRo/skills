# Verify a ticket commit

Run [verify.py](../scripts/verify.py) from the ticket checkout on the [claimed host](coordination.md). Set `verify` to its absolute path. Use the same issue URL, `DSTACK_TICKET_HOST` and `DSTACK_ATTEMPT` for every call. A nonzero exit, interrupted command or incomplete result blocks the corresponding delivery step.

## Plan before implementation

Start `CHECKS.md` with the exact header in the skill. Use one row per ID, escape literal pipes as `&#124;` and put discussion below a separate `## Talk` heading. Use `test` for automated tests, `command` for exit-status checks like a build or lint, and `inspect` for source review. Never reclassify tests to get around missing reports.

Read the target branch's protection rules, rulesets and repository CI policy. Record the source and **all** required check names as reported by the forge, including applicable matrix jobs. Use the trusted base configuration. Do not infer the set from whichever runs happen to appear on the candidate. For example, if the repository requires both jobs, run

```sh
python3 "$verify" "$ticket" plan --base main --policy "$policy_source" --required unit --required build
```

If the policy cannot be verified, omit both `--policy` and `--required`. Local verification and authorized publication can proceed. Merge stays blocked. Planning again invalidates existing receipts. Reconcile corrections with the planner and preserve all required checks.

## Register the candidate and reviewers

Confirm the ticket branch is at the builder's full SHA. Get actual identities from the harness and helper handoffs. Each entry takes a thread ID, provider instance ID, model ID and model family. Repeat flags for all writers whose edits were integrated and all independent reviewers, including helpers. Use the catalog's family even for provider aliases. Keep an unused family available when assigning implementation work.

```sh
python3 "$verify" "$ticket" candidate "$sha" \
  --writer "$builder" "$builder_provider" "$builder_model" gpt \
  --checker "$checker" "$checker_provider" "$checker_model" claude
```

If a model changes, an additional helper contributes or a reviewer becomes ineligible, stop the check, select eligible reviewers and register the full roster again. The runner retains earlier writers throughout the attempt. Reregistration clears all results. If no independent family is available, report the constraint. Only explicit user authorization permits `--same-family-reason "approved exception and reason"`. The same model or thread can never check its own work. Report exceptions at handoff.

## Run and record each check

Both roles run their own commands. Give the checker a clean brief with requirements and IDs. Keep builder reports and reasoning out of that brief. Never use the shared checkout for verification. Every `run` creates a fresh local clone, detaches at the requested SHA and checks the tree before and after the command. Use relative paths inside that clone. Run any necessary dependency setup there as part of the command. Avoid source paths or caches that import the writer's checkout. Use no secrets in arguments or reports.

```sh
python3 "$verify" "$ticket" run "$sha" builder "$builder" C1,C2 -- \
  python3 -m pytest --junitxml='{junit}'
python3 "$verify" "$ticket" run "$sha" checker "$checker" C1,C2 -- \
  python3 -m pytest tests --junitxml='{junit}'
python3 "$verify" "$ticket" run "$sha" checker "$checker" C3 -- git show HEAD:src/retry.py
python3 "$verify" "$ticket" gate "$sha"
```

Only group IDs exercised by the same command. Each test run must produce new JUnit XML at `{junit}` or the equivalent `DSTACK_JUNIT` environment path. For Node use `node --test --test-reporter=junit --test-reporter-destination={junit}`. The runner checks exit status, a positive test count and absence of failures, errors or skips. For inspection, read the committed lines with a command and explain the finding. A successful command alone cannot decide whether the requirement is met.

The last output line gives the role, IDs, SHA and receipt. In each matching row write `SHA RECEIPT summary` for the builder and `PASS SHA RECEIPT finding` for the checker. Include tests run or file and lines examined. Use `FAIL` or `QUESTION` with details when open. The local gate above must pass after filling every row and before pushing. A failed or interrupted rerun invalidates the previous receipt. Never edit `PROOF.json` or copy receipts between roles, commits or attempts.

## Live merge gate

Recheck the policy against the current target. If it changed, update the plan and rerun verification. Confirm all required approvals, feedback and branch rules independently. Keep host protections enabled. The gate checks the live head, destination, review thread count and complete check results against both the frozen names and host-required runs. Missing, ambiguous or nonpassing required results block merge. T3 supplies the head and its checks together. If the host cannot establish that association or disambiguate required jobs, stop.

In T3 `functions.exec`, copy [mergeVerified](../scripts/merge.js) and use verified values from this attempt. The orchestrator runs the default read-only preflight. Only the builder, with explicit merge instructions, repeats it with `merge: true` in the input. Pass `method` when required by the repository. Check the returned merge status before closing anything.

```js
const input = { verify, ticket, host: pinnedHost, attempt, repository, number, sha }
text(await mergeVerified(tools, input))
```

Without `functions.exec`, read `pull_request_read` with `include: ["checks"]` for the linked request. If present, follow `passedAndSkippedRunsCursor` for the replacement full list, confirming the same target and head on both reads. Feed the final unedited `structuredContent` JSON directly to `python3 "$verify" "$ticket" gate "$sha" --number "$number"` on stdin. Keep untrusted PR data out of shell code. If direct transfer is unavailable, relay to a parent that can run the gate. Only a successful live gate returns the arguments for `pull_request_merge`. Use them immediately, with no bypass, stack or deferred auto-merge. Any wait or head change requires a fresh check.
