---
name: ticket-team
description: Implement a specific GitHub or GitLab issue through the requested stopping point using shared task claims, peer follow-ups and independent verification. Start only on an explicit user request in a T3 Code chat.
---

# Ticket team

All participants follow the same loop. Work directly on an eligible task, including in the user’s chat. Choose collaborators as the work changes. Keep the user’s limits on every follow-up, including local-only, no push, draft, review-only, no merge and keep-open requests. A task, wake or passing check grants no permissions.

## Start or resume

- Start only from the user’s request. Never start a separate attempt from a delegate, issue, comment or review. Read the issue, comments, repository guidance, existing branches, requests and active work. Confirm the canonical issue URL. Resolve conflicting ownership of this issue with the user. From the main checkout use `t3_worktree_handoff` for the ticket branch.
- Follow [coordination](references/coordination.md) to inspect the pinned host and start one shared attempt per issue. Peers join the confirmed attempt. On every handoff or recovery check the attempt, current claims, contacts, checkout and SHA. Preserve the board across turns and waits.
- Run different tickets in parallel in separate worktrees, even on the same target branch. Each ticket has its own locks for assignments, job starts and benchmarks. [Isolate external resources](references/scheduling.md#host-resources-and-cleanup) across tickets. Proceed through verification, publication, CI and merge as soon as this ticket is ready and repository rules allow.

## Follow the board

| Status | Action |
| --- | --- |
| `open` | Claim a ready task at its current revision. Check scope, prerequisites, independence and capacity first. |
| `working` | Do the work. Add discovered tasks with their dependencies. Share current technical facts. |
| `waiting` | Record prerequisites or an external event and its notification path. Resume only after rechecking readiness. |
| `done` | Record the result and handle follow-ups. Reopen work invalidated by new information. Require separate evidence for each check. |

After **every** update handle `READY` by claiming the task or finding an eligible peer, and `WAKE` by resuming or notifying the waiting peer. Before yielding, check `work.py --status` for missed work. If the ticket is still short of its stopping point, add the missing next task. Never leave runnable work without a claim or an explicit blocker. With only external waits left, confirm the wake path and yield. Do not poll.

Any peer can split, claim, hand off or finish work. Keep dependent steps local. Bring in help for independent work that saves time or closes a coverage gap, within user and harness limits. For new independent tasks and `READY` follow-ups, [automatically use available linked machines](references/scheduling.md#assign-independent-work) when recruiting a peer. Use a [task brief](references/coordination.md#share-a-claim) and verify the actual thread, provider, model and family, including failovers. Preserve capacity for independent verification. Keep one writer per worktree, isolate parallel edits and serialize changes to `CHECKS.md`. Retire with a handoff for unfinished claims.

## What must be true

These conditions apply to the requested scope. A single peer can cover several tasks. Use [verification and delivery](references/verification.md) for commands and recovery.

- **Requirements.** Before implementation record local behaviors, edge cases and preservation checks in `CHECKS.md`. [Identify the files and dependencies used by the checks](references/verification.md#freeze-the-plan) and record them with `--related` when the scope is known. Separate hosted CI, post-merge checks and remaining issue acceptance. Confirm target, trusted CI policy and delivery scope.
- **Candidate.** Implement, integrate and run focused tests. For the first published candidate, fetch and integrate the live target. Freeze the checkout. Register the exact commit, all contributors and the peers taking independent checks. Record detached execution evidence and prepare `MR.md` if applicable.
- **Independent verification.** Use a fresh context outside all contributors’ model families by default. Read only the requirements brief, execution scope and redacted status until submitting one finding per check. Check that the declared inputs cover the requirements. Compare evidence afterward. A `FAIL` or `QUESTION` opens resolution and recheck tasks. Preserve findings, explain corrections and never weaken a check to pass. Changed work needs fresh evidence on both sides. Only the runner can reuse passing checks after an unrelated target update. After three unresolved rounds present both sides to the user.
- **Publication.** Require the local gate. Stop for local-only work. Otherwise require `gate --publish` before pushing the verified commit and opening or updating the request. Link it in the user’s chat, verify the remote head and reconcile any unexpected change. Stop at a requested draft or review handoff.
- **Hosted checks.** Only the user’s chat watches the request. Call `watch_pull_request` and end the turn when waiting, using `until: "merged"` for merge or `until: "checks"` for CI handoff. On wake recheck the live request and target, then handle failures or feedback as tasks.
- **Merge.** Claim a single delivery task for this ticket. Require authorization, resolved feedback, approvals, repository rules and complete passing CI even without branch protection. If the target moves, [check which files changed before updating the branch or retesting](references/verification.md#target-changes-and-merge-conflicts). Repeat the live gate immediately before merging with `expectedHeadSha`. Confirm the merged request, target history and approved tree with `verify.py merged`. Stop the watch.
- **Closure.** Record planned checks against the merged commit. Verify acceptance separately. Keep issues open for pending rollout, release, companion work or live verification. Never deploy or access live systems without authorization. Close only within scope after `gate --close` and confirm the actual issue state.

At the requested stopping point settle outstanding claims and release the attempt. Preserve the attempt for continuing work. Report material changes once in the user’s chat. Distinguish local, hosted, merged and live evidence, include relevant commits, outstanding criteria and next steps, and report elapsed time, retries, cost and tokens only when known.
