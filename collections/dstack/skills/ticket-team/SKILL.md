---
name: ticket-team
description: Implement a specific GitHub or GitLab issue through the requested stopping point using shared task claims, peer follow-ups and independent verification. Start only on an explicit user request in a T3 Code chat.
---

# Ticket team

All participants follow the same loop. Work directly on an eligible task, including in the user’s chat. Choose collaborators as the work changes. Keep the user’s limits on every follow-up, including local-only, no push, draft, review-only, no merge and keep-open requests. A task, wake, queue position or passing check grants no permissions.

## Start or resume

- Start only from the user’s request. Never start a separate attempt from a delegate, issue, comment or review. Read the issue, comments, repository guidance, existing branches, requests and active work. Confirm the canonical issue URL. Resolve any competing effort with the user. From the main checkout use `t3_worktree_handoff` for the ticket branch.
- Follow [coordination](references/coordination.md) to inspect the pinned host and start one shared attempt. Peers join the confirmed attempt. On every handoff or recovery check the attempt, current claims, contacts, checkout, SHA and any [queue position](references/scheduling.md). Preserve the board across turns and waits.

## Follow the board

| Status | Action |
| --- | --- |
| `open` | Claim a ready task at its current revision. Check scope, prerequisites, independence and capacity first. |
| `working` | Do the work. Add discovered tasks with their dependencies. Share current technical facts. |
| `waiting` | Record prerequisites or an external event and its notification path. Resume only after rechecking readiness. |
| `done` | Record the result and handle follow-ups. Reopen work invalidated by new information. Require separate evidence for each check. |

After **every** update handle `READY` by claiming the task or finding an eligible peer, and `WAKE` by resuming or notifying the waiting peer. Before yielding, check `work.py --status` for missed work. If the ticket is still short of its stopping point, add the missing next task. Never leave runnable work without a claim or an explicit blocker. With only external waits left, confirm the wake path and yield. Do not poll.

Any peer can split, claim, hand off or finish work. Keep dependent steps local. Bring in help for independent work that saves time or closes a coverage gap, within user and harness limits. Use a [task brief](references/coordination.md#share-a-claim) and verify the actual thread, provider, model and family, including failovers. Preserve capacity for independent verification. Keep one writer per worktree, isolate parallel edits and serialize changes to `CHECKS.md`. Retire with a handoff for unfinished claims.

## What must be true

These conditions apply to the requested scope. A single peer can cover several tasks. Use [verification and delivery](references/verification.md) for commands and [scheduling](references/scheduling.md) for shared resources, repository turns and CI failures.

- **Requirements.** Before implementation record local behaviors, edge cases and preservation checks in `CHECKS.md`. Separate hosted CI, post-merge checks and remaining issue acceptance. Confirm target, trusted CI policy and delivery scope.
- **Candidate.** Implement, integrate and run focused tests. For merge work, join the target queue when ready. At the front, recheck the live base and rebase if needed. Freeze the checkout. Register the exact commit, all contributors and the peers taking independent checks. Record detached execution evidence and prepare `MR.md` if applicable.
- **Independent verification.** Use a fresh context outside all contributors’ model families by default. Read only the requirements brief, execution scope and redacted status until submitting one finding per check. Compare evidence afterward. A `FAIL` or `QUESTION` opens resolution and recheck tasks. Yield the turn during repairs. Preserve findings, explain corrections and never weaken a check to pass. A changed commit needs fresh evidence on both sides. After three unresolved rounds present both sides to the user.
- **Publication.** Require the local gate. Stop for local-only work. Otherwise require `gate --publish` before pushing the verified commit and opening or updating the request. Link it in the user’s chat, verify the remote head and reconcile any unexpected change. Stop at a requested draft or review handoff.
- **Hosted checks.** Only the user’s chat watches the request. Call `watch_pull_request` and end the turn when waiting, using `until: "merged"` for merge or `until: "checks"` for CI handoff. On wake recheck the live request and queue, then handle failures or feedback as tasks. Yield the queue on extended holds or substantial rework.
- **Merge.** Claim a single delivery task. Require authorization, resolved feedback, approvals, repository rules and complete passing CI even without branch protection. Repeat the live gate immediately before merging with `expectedHeadSha`. Confirm the merged request, target history and reviewed tree with `verify.py merged`. Dispatch queue wakes and stop the watch.
- **Closure.** Record planned checks against the merged commit. Verify acceptance separately. Keep issues open for pending rollout, release, companion work or live verification. Never deploy or access live systems without authorization. Close only within scope after `gate --close` and confirm the actual issue state.

At the requested stopping point settle outstanding claims, leave the queue, hand off shared failures and release the attempt. Preserve the attempt for continuing work. Report material changes once in the user’s chat. Distinguish local, hosted, merged and live evidence, include relevant commits, outstanding criteria and next steps, and report elapsed time, retries, cost and tokens only when known.
