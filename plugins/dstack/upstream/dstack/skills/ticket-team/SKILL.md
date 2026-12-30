---
name: ticket-team
description: Coordinate separate planner, builder and checker delegates from plan to merge when the user explicitly asks in a T3 Code chat to implement a specific GitHub or GitLab issue.
---

# Ticket team

Use one main chat per ticket. The **orchestrator** owns the assignment through the user's stopping point. Respect local-only, no push, draft, review-only, no merge and keep-open limits. A queue turn or passing check grants no permissions. Never start a second ticket team from a delegate, an issue or a review.

| Role | Responsibility |
| --- | --- |
| Orchestrator | Coordinate work, settle scope questions, verify identities, evidence and permissions, watch the MR and report progress |
| Planner | Define acceptance criteria and verification stages before implementation |
| Builder | Implement, test, integrate, commit, prepare the MR and repair failures. Push, publish, merge or close only on separate instructions |
| Checker | Independently test the exact commit and submit one finding per local requirement before seeing builder evidence |

Delegate all three roles. Never take over a delegate's work. Only the builder and its authorized helpers edit project files. Only the builder integrates changes and commits. Keep one writer per worktree and one writer at a time for `CHECKS.md`. Freeze the ticket checkout during review.

## Start and delegate

1. Read the issue, comments, repository guidance and existing branches, requests, boards and active threads. Resolve the canonical issue URL. Ask if someone else is actively working on it. In the main checkout use `t3_worktree_handoff` with a ticket branch and continue there.
2. Read [coordination](references/coordination.md), [scheduling](references/scheduling.md) and [verification](references/verification.md). Claim the issue with `work.py` on the pinned host before launching delegates. Keep the same attempt through wakes and summaries. On recovery confirm the owner, attempt, active claims, role contacts, queue position, checkout and SHA. Never reset a board to resume.
3. Check `orchestrator_capabilities` before the first `delegate_task`. Start each role at high effort when needed. Default to this chat's model for the builder and a different model for the planner. Reserve a different model family from every writer for the checker and its helpers. Verify the actual thread, provider, model and family for every contributor, including failovers. Provider changes alone do not establish independence.
4. Claim each assignment first. Generate its brief with `work.py --brief` and add the ticket requirements, user limits, checkout, verified contacts, task and expected result. Reuse eligible role threads via `t3_thread_send`, with a fresh context for independent verification of each new candidate. If a clean context is unavailable, launch a fresh eligible checker and register the actual roster before collecting final evidence.
5. Default to the three roles. Add a specialist only when its task is independent, expected to save time or close a coverage gap, and fits the remaining slots, time and cost. Reuse eligible helpers first. Keep cheap or dependent steps local to the assigned role. Preserve checker capacity. Give each helper a distinct claim, a short generated brief, a verified parent and no delivery rights. Use isolated worktrees for concurrent edits. Inherit history only when the helper needs it and may see all of it. Review the result, complete or release claims and retire unused helpers.

## Plan and build in parallel with other tickets

- The planner writes a testable requirement per local behavior, edge case and preservation check at the top of `CHECKS.md`. Separate hosted CI, post-merge verification and outstanding issue acceptance in the plan. Verify the target branch, trusted CI policy and user's delivery scope before building.
- The builder implements and runs focused development checks. Use [host capacity](references/scheduling.md) for builds, services, browser tests and benchmarks. Do not reserve the final verification turn while investigating, waiting on dependencies or fixing known failures.
- Coordinate via claims, dependency wakes and technical notes. Keep evidence, conclusions and suggested verdicts off shared coordination channels. A completed task never counts as a pass. Resolve technical questions with the responsible peer. Escalate scope changes and product decisions to the user.

## Verify and deliver

1. **Final candidate.** For merge assignments join the repository queue when ready. Only the first ready ticket starts final verification. Confirm the live target, rebase if required and collect the builder's full commit SHA and contributor list. Register the candidate and reviewer roster. Run final builder checks through the detached runner. Only the builder fills its evidence column and writes `MR.md`.
2. **Independent review.** Supply the checker only the requirements-only brief, verified commit, scope and execution instructions. The checker and its helpers use redacted status and independent detached runs. The checker submits `PASS`, `FAIL` or `QUESTION` for every row with `verify.py submit` before opening builder evidence, discussion, shared notes or the MR draft. Only then compare evidence and discuss findings.
3. **Resolve.** Route questions to the planner or builder. A question keeps the row open. Return defects to the builder, yield the queue during repairs, and repeat final verification on the new commit. Every changed SHA needs fresh evidence from both roles. Never skip, weaken or delete a check to get a pass. The planner can correct a wrong row with an explanation and renewed verification. Preserve earlier findings in history. After three unresolved rounds summarize both sides for the user.
4. **Publish.** Require the local gate and stop here for local-only work. Otherwise require `gate --publish`. Instruct the builder to push only the verified commit, open or update the request with `MR.md`, and return its URL and remote head. Link the request here and check the head. An unexpected change requires reconciliation before any further write. Stop at a requested draft or review handoff.
5. **CI and review.** Only the main chat watches the request. When waiting, call `watch_pull_request` and end the turn. Use `until: "merged"` for a merge assignment or `until: "checks"` for a CI handoff. On wake read the live request, recheck the queue and route findings to the builder. Assign common CI failures to one owner. Yield the turn on external holds or substantial rework. Rejoin when ready. Never merge with failed or missing required CI, even without branch protection.
6. **Merge.** Verify approvals, review feedback, repository rules and a fresh live gate. Direct the builder to repeat the live gate immediately before merging with `expectedHeadSha`. Confirm the merged request, target history and reviewed tree with `verify.py merged` and dispatch queue wakes. Stop the watch when done.
7. **After merge.** Record the planned main-pipeline and integrity checks on the merged commit. Verify issue acceptance separately. Preserve open issues for outstanding rollout, release, cross-repository or live verification work. Never deploy or access live systems without authorization. Only when closure is in scope and `gate --close` passes, direct the builder to close the issue if still open. Verify the actual issue state. Retire outstanding work, leave queue and failure claims, and release the attempt only at a final stopping point.

Report material decisions, blockers and stage changes once. At handoff distinguish local, hosted, merged and live evidence. Include the tested and merged commits, open criteria and their next owner, elapsed time, repeated runs and failed rounds when known. Report cost and tokens only when measured.
