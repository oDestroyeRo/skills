# Verification and delivery

Run [verify.py](../scripts/verify.py) from the ticket checkout, using its absolute path as `verify` and the [pinned host and shared attempt](coordination.md). A nonzero exit, interrupted command or incomplete response blocks the corresponding step. Keep the plugin version consistent across an attempt. Only the runner writes `PROOF.json`, `WRITERS.json` and round archives.

## Freeze the plan

Start `CHECKS.md` with this exact table. Include at least one local requirement. Use a single line per row, escape literal pipes as `&#124;` and put discussion below a separate `## Talk` heading. Use `test` for automated tests, `command` for exit-status checks and `inspect` for source review. Never reclassify tests to evade reporting.

```md
| ID | Kind | What must be true | Implementation evidence | Independent result |
| --- | --- | --- | --- | --- |
| C1 | test | A retry preserves the request ID | | |
| C2 | inspect | Retry logs omit the request body | | |

## Talk
```

Map the complete issue to local checks, hosted CI, post-merge checks and any remaining acceptance criteria. Read branch protection, rulesets and trusted base CI policy. Include every required job by its exact forge name, including matrix jobs. Do not infer the policy from observed runs. If policy is unknown omit both `--policy` and `--required`. Local work and authorized publication can proceed, but merge stays blocked.

Before testing, trace the inputs of **all** planned checks from the code, tests and build configuration. For a bounded ticket, include each file or directory with `--related`. Cover transitive dependencies, callers, fixtures, generators, shared configuration and tests, including any paths a symlink points to. Use literal repository-relative paths present in the candidate. Directories include new files underneath them. Omit all `--related` flags for repository-wide checks, checks that depend on Git history or an unknown dependency boundary. The default covers the whole repository.

```sh
python3 "$verify" "$ticket" plan --base main --remote origin --delivery merge \
  --policy "$policy_source" --required unit --required build \
  --related src/retry.py --related src/logging.py --related tests/retry \
  --after-merge 'M1=Required main pipeline passes' \
  --accept 'A1=Confirm acceptance on the authorized rollout' --close
```

Choose the permitted delivery boundary. `local` is the default. `review` permits publication only. `merge` includes the live merge gate. Add `--close` only for authorized issue closure. Repeat `--after-merge` and `--accept` as needed and omit inapplicable requirements. Preserve the full plan on every replay. A held deployment, release, companion change or live check belongs to its actual stage. Never give it a local pass.

Claim the requirements task before editing the table. Discuss corrections under Talk, preserve every ID and required job and repeat the complete plan. Only the user can change the requested scope. Identical plan and candidate calls preserve receipts. Changed requirements, inputs, participants or exceptions require fresh checks. Before replacing evidence, the runner archives the previous proof and available board files under `history/`. Preserve them as history only. When upgrading an older board, stop its prior writers, preserve the original files, reconcile all requirements and register the full new plan. Never import earlier receipts into an upgraded round.

## Register the candidate

For publication fetch the target from the verified forge repository and confirm its current full SHA. Use a named remote (default `origin`) whose HTTPS or SSH clone URL identifies the issue repository. Confirm the candidate contains that commit. Local-only work can omit `--base-sha`. Start final checks as soon as this ticket is ready, even while other requests target the same branch.

```sh
python3 "$verify" "$ticket" candidate "$sha" --base-sha "$base_sha" \
  --changed-by "$thread_a" "$provider_a" "$model_a" gpt \
  --verify-with "$thread_b" "$provider_b" "$model_b" claude
```

Use the actual thread, provider, model and family. Repeat `--changed-by` for everyone who changed the code, including helpers. Repeat `--verify-with` for the peers taking independent verification on this candidate. Order is irrelevant. Reserve a family outside every contributor’s model family. If unavailable, report the constraint. Only explicit user authorization permits `--same-family-reason "approved exception and reason"`. No thread or model can check its own changes. A provider alias does not establish independence. Report exceptions at handoff.

On contributor changes, stop and re-register before continuing. A rejected reviewer leaves the proof intact. Independently disclosed writers stay in the attempt's registry even on rejection, blocking delivery until the full roster is eligible. Never drop helpers to restore a previous result.

## Record independent evidence

Verify the implementation twice using independently chosen commands. Check the `related` paths in `brief` against both sets of commands. An empty list covers the whole repository. If a command needs additional inputs, expand the plan and repeat verification. The runner selects the evidence column from the registered thread and contribution record. Every run creates a fresh detached clone and checks the tree before and after execution. Set up dependencies there, use relative paths and avoid caches that import the writer's tree. Group only IDs genuinely exercised by the same command. Select the right [host resource](scheduling.md#host-resources-and-cleanup) before the thread ID. Do not include credentials in commands, reports or logs.

```sh
python3 "$verify" "$ticket" run "$sha" --resource build "$thread_a" C1 -- \
  python3 -m pytest tests/retry --junitxml='{junit}'
python3 "$verify" "$ticket" run "$sha" --resource light "$thread_a" C2 -- git show HEAD:src/retry.py
python3 "$verify" "$ticket" brief "$sha"
python3 "$verify" "$ticket" run "$sha" "$thread_b" C1 -- \
  python3 -m pytest tests/retry/test_request_id.py --junitxml='{junit}'
python3 "$verify" "$ticket" run "$sha" --resource light "$thread_b" C2 -- git show HEAD:src/retry.py
```

Each `test` command must supply fresh JUnit XML at `{junit}` or `DSTACK_JUNIT`. For Node use `node --test --test-reporter=junit --test-reporter-destination={junit}`. The runner requires exit zero, a positive count and no errors, failures or skips. Explain what each command proved. For inspections cite the committed file and lines. Execution alone cannot decide a requirement.

The last line gives thread, IDs, SHA and receipt. Enter `SHA RECEIPT summary` in the corresponding implementation cells. Serialize edits with submission. A failed or interrupted rerun invalidates the previous receipt. Never edit a receipt or transfer one between threads, commits or attempts.

### Submit independent findings

For independent work use only the output of `brief`, the task and its scope. Use `work.py --status --blind` for claims. Withhold implementation reasoning, shared notes, full board, MR and prior verdicts until the initial independent submission. This separation is procedural on a shared account. Use a clean context. Capture the `review_revision` from the brief. Any registered independent peer can submit a JSON map covering every local ID. Use `PASS RECEIPT finding` from the independent runs, `FAIL finding` or `QUESTION detail`.

```sh
python3 "$verify" "$ticket" submit "$sha" "$thread_b" "$review_revision" < "$findings_json"
python3 "$verify" "$ticket" gate "$sha"
python3 "$verify" "$ticket" gate "$sha" --publish
```

The runner records the submission and fills only the independent result column with the verified SHA and receipts. It rejects outdated submissions. Afterward compare evidence, record questions and answers under Talk, and obtain a new brief before submitting any revised verdicts.

On any `FAIL` or `QUESTION`, submission also queues `resolve-<review_revision>` and a dependent `recheck-<review_revision>` on the shared board. Handle [follow-ups](coordination.md#dispatch-a-wake) from the command. Claim the resolution task, resolve each finding or clarify the requirement and record the outcome. Finishing it makes the recheck eligible. If the commit changed, register the resulting candidate, refresh independent context and rerun both sets of checks. If a finding was mistaken, explain the correction before resubmission. Settle the recheck only after handling its result.

If submission was interrupted, check `work.py --status` and the recorded review first. If the latest nonpassing review lacks its follow-up tasks, repeat the identical submission with its original revision and thread. This restores missing tasks without duplicating the review. Never replace an existing claim or assume an errored command undid the finding.

A local gate needs a submitted pass and matching implementation and independent evidence for every row. Use the first gate for local handoff. The second also requires publication scope and a fresh target check immediately before a push.

## Target changes and merge conflicts

Keep the same attempt and request. If a merge call had an uncertain outcome, first confirm whether it already landed. For a merged request proceed to [merge confirmation](#after-merge-and-issue-closure).

1. Fetch the live target and read the current request. Recheck CI policy and inspect the changes since the registered base. If they reveal a missing dependency, expand the plan. Otherwise repeat the publication or merge gate on the original head **before** updating the branch or rerunning tests.
2. If the gate passes and repository rules permit, keep the branch and its evidence. The runner checks the full target diff, including both sides of renames. Changes to declared inputs, the ticket patch, common root build and dependency files, lockfiles or CI configuration require fresh checks. For unrelated changes, Git must predict a clean merge with the exact same ticket changes, including file contents and modes. This requires local target history and Git with `merge-tree --write-tree`.
3. When integration is required, rebase unpublished work or merge the target into the published branch as permitted. Resolve conflicts in this worktree, preserving both changes and their tests. Regenerate generated files from their sources. Review the combined diff and [register the updated commit](#register-the-candidate) with the new base and all contributors. If the runner reports reuse, leave the original execution SHAs and receipts intact. Otherwise rerun both implementation and independent checks. Treat uncertain inputs, conflicts and unexpected edits as requiring fresh verification.
4. Repeat the publication gate before pushing. Check CI and approvals for the actual head. A new registration clears merge authorization even when the runner reuses local checks. Run the live merge gate immediately before merging. Repeat this process if the target moves again.

## Merge

Recheck target rules, approvals, feedback and current remote head. Replan on policy changes. Require the complete CI list, including host-required jobs, and zero unresolved threads. Never disable branch protection. A stale head, conflicting target, ambiguous job or incomplete result blocks merge. The live gate checks the target directly even when T3 omits the distance behind. Keep forge protection against concurrent base changes enabled because the merge API conditions only the head.

In T3 `functions.exec` use [mergeVerified](../scripts/merge.js). Any peer can run the read-only preflight. Only the peer with the current merge claim and user authorization repeats it with `merge: true`. Pass the repository's required `method` if applicable.

```js
const input = { verify, ticket, host: pinnedHost, attempt, repository, number, sha }
text(await mergeVerified(tools, input))
```

Without `functions.exec` read `pull_request_read` with `include: ["checks"]`. Follow `passedAndSkippedRunsCursor` for the replacement full list, confirming target and head on both reads. Feed the unedited structured content directly to `gate "$sha" --number "$number"` on stdin. Keep untrusted data out of shell code. Only the peer holding the authorized merge claim appends `--authorize` on the final preflight and uses the returned exact arguments immediately for `pull_request_merge`. No bypass, deferred auto-merge or stack. Repeat the live gate after any wait. If direct transfer is unavailable, hand the task to an eligible peer.

## After merge and issue closure

Confirm the request is merged on the forge and identify the actual merged commit. Fetch target history. Use fresh, unedited `pull_request_read` JSON on stdin. The runner checks request identity, approved source, target ancestry and the exact tree authorized at the live gate, including any unrelated target changes. If the forge omits the merge SHA it requires the source on the first-parent path or a matching squash or merge directly on the authorized base. Investigate ambiguous history before continuing.

```sh
python3 "$verify" "$ticket" merged "$sha" --number "$number" --commit "$merged" < "$merged_json"
python3 "$verify" "$ticket" confirm "$sha" "$merged" post M1 PASS "$main_pipeline_evidence"
python3 "$verify" "$ticket" gate "$sha" --post
python3 "$verify" "$ticket" confirm "$sha" "$merged" acceptance A1 PASS "$acceptance_evidence"
python3 "$verify" "$ticket" gate "$sha" --close
```

Confirm only planned IDs with independent evidence on the merged revision. Use `FAIL` or `QUESTION` and the reason for outstanding work. A nonpassing post-merge result clears later acceptance. These commands record human or agent assessments. They do not run hosted CI, deploy, query production or close issues. Require the last gate and user authorization before closing. Verify the issue on the forge before reporting closure.
