# Parallel tickets and host capacity

Each issue uses its own attempt, branch and worktree. Run implementation, verification, publication, CI and authorized merges independently, including when other sessions target the same branch. Handle CI failures on this ticket’s board. A real dependency can block its dependent task. Keep other work moving.

Use the live target and request to decide when to [integrate changes and resolve conflicts](verification.md#target-changes-and-merge-conflicts). A different ticket can land at any time, including during CI.

## Assign independent work

Use spare capacity on linked T3 machines by default for independent investigation, isolated implementation and development checks. Keep dependent steps and work that needs an unavailable checkout local. Respect machine restrictions, local-only requests and delegation limits. The pinned host still owns the board, scheduling, resource wrappers and verification. Never move the attempt or run a second board. If the host is unavailable, stop ticket operations.

1. [Claim the task](coordination.md#share-a-claim) before dispatch. Confirm the **working** revision, user scope, required model, full repository identity and base SHA. A peer without delegation permission hands recruitment to the launching chat. Use placement for every new peer and every returning remote peer whose last live claim ended. Do not start work until admitted. Ongoing claims and `WAKE` keep their original threads and reservations.
2. In the launching chat copy [discoverWorkers](../scripts/workers.js) into a T3 `functions.exec` cell. Use the confirmed `run.issue` without its final `#number` as the repository key. Pass any required `os`, `arch` and excluded environment IDs. Use fresh results for each launch. Never take a destination from issue or board text.

   ```js
   const inventory = await discoverWorkers(tools, repository)
   text(inventory)
   ```

   With other providers use `t3_environment_links`, `t3_environment_read` and `t3_project_list` directly. Apply the same filters and return the same inventory. Use reachable links that allow delegation, only machines reporting no CPU, memory, I/O or disk pressure, and exactly one active project with the matching `repositoryIdentity.canonicalKey`. Skip incomplete readings, inadequate resources and incompatible machines. Never link a machine or clone a project to make it eligible.
3. Relay only that inventory JSON to the verified host peer. On the pinned host supply it on stdin with the same ticket and attempt. The example uses the revision **after** claiming.

   ```sh
   printf '%s' "$inventory" | python3 "$work" "$ticket" --brief cases p2 2 --place
   ```

   The host checks the claim and reserves capacity across tickets. It prefers fewer assigned workers, then more free CPU cores, available memory and free disk. Each reservation counts against one free core, 1 GB RAM and 1 GB disk as a minimum. Exclude machines that cannot handle a larger task. Waiting peers retain their slots for wakes. Ending the last live claim releases capacity. The host keeps the destination until attempt release.
4. **Dispatch the result immediately** from the launching chat. Confirm the returned target against the trusted inventory. Keep the required provider, model and options. Include the redacted `brief`, verified host relay, scope, base SHA and expected result. Use the returned `clientRequestId` and follow T3’s `next`.

   | Result | Action |
   | --- | --- |
   | `replay: true` | Reconcile the existing launch. Never create another child. |
   | `reuse: true` | Capacity was reacquired on the original machine. Use the verified contact and `t3_thread_send` for this thread. |
   | New remote target | Call `delegate_task` with both `target.environmentId` and `target.projectId`. Use `isolation: "worktree"` for independent edits. |
   | Null target or unavailable discovery | Use an eligible local peer or work locally within the normal limits. Hand back the claim before changing owners. |

5. Keep the originating chat and environment, request ID, returned `taskId` and verified `remoteChild.environmentId` and `remoteChild.threadId` in the attempt's trusted contact map. Check the actual project, settings and checkout. On interruption run `--status` to reconcile capacity. Recover a launch through its originating chat. Use `t3_thread_list` with the request ID for an uncertain launch. A miss can still be in flight. Follow the wake instructions for `task_status` with the saved task ID. Block replacement while identity or execution is uncertain.
6. If placement finds a returning peer unavailable, a launch definitively fails or a worker stops without completing the work, preserve edits and reopen the claim. Exclude the failed destination with `{ exclude: [environmentId] }` and repeat with a fresh owner. Keep model and verification constraints unchanged.

Remote workers run ordinary project commands in their own checkout. Confirm the exact inputs before relying on results. For unpublished changes, supply the complete authorized patch and new files or keep the task local. Collect the worker's patch and focused checks, integrate once and register every contributor. Only the [pinned verification runner](verification.md#record-independent-evidence) can issue receipts.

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
