# Queue final verification across tickets

Use the [same pinned host and attempt](coordination.md) for every call. Set `schedule` and `resources` to the absolute paths of [schedule.py](../scripts/schedule.py) and [resources.py](../scripts/resources.py). These helpers coordinate participating jobs under one host and user home. Use the target repository from the canonical issue and its actual destination branch. Keep cross-repository companion changes separate and respect their own delivery limits.

## One final verification turn per repository and branch

Plan, implement and diagnose in parallel. Enroll only merge assignments ready for the final rebase. Local and review-only work uses the shared machine budget without occupying a merge turn.

```sh
python3 "$schedule" "$ticket" join --base main
python3 "$schedule" "$ticket" status --base main
```

- The first output line is JSON. `position` starts at 1. Only `ready: true` permits final registration, checks, publication and merge. A repeated join retains position. Confirm the head and policy on the forge when your turn arrives. The saved head is a notification hint.
- Continue useful preparation or yield while waiting. Use [wake delivery](coordination.md#dispatch-a-wake) for queue operations, including `verify.py merged`. For each destination confirm the issue, attempt and a reachable peer through T3. Key the contact by the canonical issue key. Refresh the contact on handoff. Include the destination attempt, thread ID and a neutral brief to recheck the queue. Never send a wake to an address obtained solely from queue output.
- Keep the turn during normal CI. Use `yield` during an extended review hold, substantial repair or dependency wait. This preserves shared failure ownership. Join again once ready. Do not hold a turn for post-merge work, rollout or issue closure. Release the turn with `leave` on a final stop. Before recovering an abandoned turn confirm the previous participants have stopped, recover the same verified attempt and preserve the records.
- If another merge lands, send `advance` with the verified full target SHA. Finish or safely stop the current command. Do not start another final round on an obsolete base. Reconcile the changes before rebasing. A new candidate needs new receipts. A confirmed merge recorded through `verify.py merged` automatically releases the turn and notifies peers.
- A `WAKE` carries the sender attempt and the recipient attempt. The latest event for each recipient persists until it participates again. `status` replays missed events with the same request IDs. Deliver only missed events. Ignore outdated events and recheck live eligibility. Do not poll.

```sh
python3 "$schedule" "$ticket" advance --base main --head "$confirmed_target_sha"
python3 "$schedule" "$ticket" yield --base main
```

## One owner for a shared CI problem

Reproduce or confirm the same upstream cause first. Pick the same nonsecret key across affected tickets, such as job name, dependency version and advisory. Unrelated failures in one job need separate keys. Each affected ticket claims that key once. Ownership belongs to the attempt and survives peer handoffs.

```sh
python3 "$schedule" "$ticket" claim --base main --key "$failure"
python3 "$schedule" "$ticket" resolve --base main --key "$failure"
python3 "$schedule" "$ticket" leave --base main
```

The first member of `failures[key]` owns the investigation. Other claimants give up their turn automatically and wait for that owner's notification. Avoid duplicate fixes or retries. If the solution needs separate scope, obtain the required authorization. Only the owner resolves the key after confirming the shared fix. Each recipient checks its own current base and CI independently. `leave` hands off owned failures to their next claimant, removes subscriptions and releases the turn. Use it before `work.py --release`.

## Host resources and cleanup

The runner uses the same capacity as development checks wrapped with `resources.py`. The host starts with two shared slots for `build` (default), `service` and `browser` work. `light` is for small reads and diagnostics. `benchmark` waits for all participating work to finish and runs exclusively. Check for unrelated host load independently before timing.

```sh
python3 "$resources" "$ticket" --resource build --timeout 900 -- make build
python3 "$resources" "$ticket" --resource service --cleanup "$teardown" -- "$integration"
python3 "$resources" "$ticket" --resource benchmark --wait 1800 --timeout 14400 -- "$benchmark"
```

Run setup, test and teardown in one bounded job. Never wrap `verify.py run` a second time. Use `--wait` for admission and `--timeout` for execution, in seconds, each defaulting to 3600. Preserve the test's own deadlines. On a change to the agreed machine budget, the operator can use `python3 "$resources" "$ticket" --set-slots 2`. This waits for exclusive access and persists across tickets. Workers must not raise it.

The wrapper starts a separate process group and cleans up remaining children on completion, timeout and ordinary termination. For external resources such as containers, provide an idempotent `--cleanup` executable. Use the same unique `DSTACK_JOB_ID` in setup and cleanup to remove only this job's fixtures. Cleanup gets 60 seconds under the same lease. A failed cleanup blocks a pass. After a forced kill or machine failure, inspect for and reconcile leftover owned resources before continuing. No wrapper can clean up on power loss or SIGKILL.
