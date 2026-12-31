# Parallel tickets and host capacity

Each issue uses its own attempt, branch and worktree. Run implementation, verification, publication, CI and authorized merges independently, including when other sessions target the same branch. Handle CI failures on this ticket’s board. A real dependency can block its dependent task. Keep other work moving.

Use the live target and request to decide when to [integrate changes and resolve conflicts](verification.md#target-changes-and-merge-conflicts). A different ticket can land at any time, including during CI.

## Host resources and cleanup

Use the [pinned host and attempt](coordination.md) for every call. Set `resources` to the absolute path of [resources.py](../scripts/resources.py).

The runner uses the same capacity as development checks wrapped with `resources.py`. The host starts with two shared slots for `build` (default), `service` and `browser` work. `light` is for small reads and diagnostics. `benchmark` waits for all participating work to finish and runs exclusively. Check for unrelated host load independently before timing.

```sh
python3 "$resources" "$ticket" --resource build --timeout 900 -- make build
python3 "$resources" "$ticket" --resource service --cleanup "$teardown" -- "$integration"
python3 "$resources" "$ticket" --resource benchmark --wait 1800 --timeout 14400 -- "$benchmark"
```

Run setup, test and teardown in one bounded job. Never wrap `verify.py run` a second time. Use `--wait` for admission and `--timeout` for execution, in seconds, each defaulting to 3600. Preserve the test's own deadlines. On a change to the agreed machine budget, the operator can use `python3 "$resources" "$ticket" --set-slots 2`. This waits for exclusive access and persists across tickets. Workers must not raise it.

The wrapper starts a separate process group and cleans up remaining children on completion, timeout and ordinary termination. For external resources such as containers, provide an idempotent `--cleanup` executable. Use the same unique `DSTACK_JOB_ID` in setup and cleanup to remove only this job's fixtures. Cleanup gets 60 seconds under the same lease. A failed cleanup blocks a pass. After a forced kill or machine failure, inspect for and reconcile leftover owned resources before continuing. No wrapper can clean up on power loss or SIGKILL.
