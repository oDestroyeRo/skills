---
name: ticket-team
description: Coordinate separate planner, builder and checker delegates from plan to merge when the user explicitly asks in a T3 Code chat to implement a specific GitHub or GitLab issue.
---

# Ticket team

The main thread is the **orchestrator only**. Delegate all three roles and keep this chat responsible for the ticket through closure. Delegates and their helpers stay within their assignments and never start another ticket team.

| Role | Thread | Responsibility |
| --- | --- | --- |
| Orchestrator | Main chat | Coordinate the three roles, resolve escalations, verify evidence and merge conditions, watch the MR and report to the user |
| Planner | Delegate | Define the checks and clarify what the ticket requires |
| Builder | Delegate | Implement, test, commit, document evidence and fix failures. Publish, merge and close only when the orchestrator requests each step |
| Checker | Delegate | Independently test the exact commit and record the verdict for each check |

Never take over a delegate's work, even for a small fix. If a delegate is blocked, resolve the blocker or report it. Only the builder and its helpers edit project files. The builder integrates their changes and commits to the ticket branch. Only the main thread watches the MR.

## Delegation

- Use one main chat per ticket. Check `orchestrator_capabilities` before the first `delegate_task`. By default use this chat's model for the builder. Choose a model different from the builder's for both planner and checker.
- Start the planner, builder and checker once each when first needed with `delegate_task` at high effort and `isolation: "shared"`. Keep each role's `childThreadId` and use `t3_thread_send` for follow-ups, fixes and rechecks. After a summary, recover the existing threads, reread `WORK.md` and `CHECKS.md`, and confirm the current commit.
- Send each role its assignment, relevant ticket details, user limits, checkout, file paths and expected result. Keep one writer per worktree and one writer at a time for `CHECKS.md`. Isolate concurrent code edits in separate worktrees. Only the builder integrates them. Keep the ticket checkout unchanged while the checker works.
- Include the following instruction in every role brief and follow-up, with the board path, update command and parent contact. Explicitly lift any outdated helper ban you added to an earlier brief. Preserve user and harness restrictions.

> On each assignment, follow-up or new discovery, look for independent work. Check the board for an owner first. Delegate useful parallel work directly, including to further helpers, and keep quick or dependent steps local. Let the harness decide team size, depth and concurrency. Give each helper a distinct task, context, permissions, expected result and board access or a relay contact. Pass this entire instruction to them and repeat it on follow-ups. Stay within this ticket team and your assigned permissions. Verify each result and own the outcome.

Planners can split research by requirement, builders can pursue independent fixes, and checkers can divide read-only investigations at the same SHA. Helpers return findings to their parent. They never edit `CHECKS.md` or `MR.md`, push, publish, merge or close the ticket.

## WORK.md

Use one board at `~/.t3/ticket-checks/<project>-<ticket>/WORK.md` on the ticket host. Set `$ticket` to `<project>-<ticket>` and `$work` to the absolute path of [scripts/work.py](scripts/work.py). The first claim creates the board. Search by task, owner or dependency before claiming work.

| Task | Revision | Owner | State | Scope, dependency or handoff |
| --- | --- | --- | --- | --- |
| C7-retry | 2 | builder/cache | waiting | Waiting for the retry interface from builder/api |

Use `python3 "$work" "$ticket" TASK REVISION OWNER STATE "NOTE"` for every update. Use stable IDs without spaces. Start a new row at revision `0`, then use its current revision. If an update conflicts, reread the row and coordinate with its owner. Replace stale notes in place, retaining useful decisions and the relevant commit SHA.

```sh
python3 "$work" "$ticket" C7-retry 0 builder/cache working "Trace retry behavior"
python3 "$work" "$ticket" C7-retry 1 builder/cache waiting "Waiting for the retry interface from builder/api"
```

- **Recruit.** Claim each distinct task as `working` for yourself or a helper. Before launch, give the helper its task ID, owner name and current revision. Release the claim if launch fails. If extra helpers are unavailable, the assigned role handles its own work or reports the blocker.
- **Wait and resume.** Mark blocked work `waiting` with the dependency and who can unblock it. Work elsewhere or yield until notified. Message the waiting owner when ready. Resume the same thread, check the current scope and SHA, and mark it `working` again.
- **Hand off or finish.** Leave the next step or result. The current owner sets `open` to release a task or `done` to finish it. To redo completed work, reopen it first. Confirm a missing owner has stopped before releasing its claim on its behalf. Retire helpers once they return their results. Keep the three role threads available for follow-ups.
- **Communicate directly.** Resolve technical questions with reachable peers. Relay through a parent when direct messaging or board access is unavailable. Escalate conflicts, scope changes and delivery decisions to the orchestrator. Keep builder evidence and proposed verdicts off the board so the checker can judge independently. A `done` row never counts as a pass.

## CHECKS.md

Keep it at `~/.t3/ticket-checks/<project>-<ticket>/CHECKS.md`, outside the repository. Keep the draft MR text next to it as `MR.md`.

| ID | What must be true | Builder evidence | Checker result |
| --- | --- | --- | --- |

- The planner writes the rows. Only the builder fills in *Builder evidence* and writes `MR.md`. Only the checker fills in *Checker result* with `PASS`, `FAIL` or `QUESTION`, the commit, and the command it ran or the lines it read.
- Nobody removes a row or makes it easier. The planner can correct a wrong row, and the checker then tests that row again. A change to what the ticket asks for needs the user.
- Have delegates record each question, answer and disagreement on one line under `## Talk`. A question never fails a check or ends the ticket.

## Steps

1. **Start.** Read the ticket and its comments. Compare any open MR, local and remote branches, existing `CHECKS.md` and `WORK.md`. Reconcile active claims with the actual threads and checkout before resuming. Ask the user if someone else is actively working on it. If this chat is in the project's main checkout, call `t3_worktree_handoff` with a ticket branch and resume there before starting delegates.
2. **Plan.** Ask the planner for one row per requirement, edge case and existing behavior to preserve. Each row must be testable before push. Check CI separately at merge. Route scope questions to the planner and ask the user only for product decisions.
3. **Build.** Have the builder implement the plan, run relevant tests, commit, write `MR.md` and fill in its evidence. Require the commit SHA and test results, then have the builder stop before pushing.
4. **Check.** Confirm all builder writes have stopped and the checkout matches the returned SHA. Send that SHA and the requirements to the checker. The checker and its helpers independently examine the code and run tests before reading builder evidence or discussing results with the builder. The checker verifies each finding and judges every row.
5. **Resolve findings.** Continue until the checker records `PASS` for every row on the current SHA.
   - For `QUESTION`, let the checker ask the planner or builder directly for the missing detail after its independent review. Relay the question if needed.
   - For `FAIL`, send the finding to the builder for a fix, tests, updated evidence and a new commit. Return the new SHA to the checker. It retests failed and affected rows and confirms which prior passes still hold on that SHA.
   - For a disagreement, relay the evidence to the checker for a decision. If a row stays open after three rounds, give the user both sides in one short message.
6. **Publish.** Verify all rows passed on the builder's SHA. Direct the builder to push only that SHA if needed, open or update the MR with `MR.md` and return the URL and remote head SHA. Link the MR in this chat, confirm the head and route existing feedback.
   - When waiting for CI or review, call `watch_pull_request` in this chat and end the turn. Use `until: "merged"` when responsible for merging or `until: "checks"` for handoff after CI. The watch stays active across wakes.
7. **Repair.** Recheck the live MR on each wake. Route CI failures, review findings and conflicts to the same builder. Require updated evidence and a new SHA for changes. Repeat steps 4–6 for each fix.
   - If the remote head changes unexpectedly at any stage, pause publication and merge. Check for concurrent work as in step 1. Have the builder reconcile the checkout without overwriting others' work, refresh evidence and return the new SHA. Resume at step 4.
8. **Merge.** Verify the current MR head has `PASS` on every row, passing CI and no open review comments. Only then direct the builder to recheck those conditions and call `pull_request_merge` with that exact `expectedHeadSha`. Confirm the merge, have the builder close the ticket if still open, verify closure and tell the user.

## Always

- Never skip, weaken or delete a test or a check to get a pass.
- Never merge with a failed or missing CI check, even without branch protection.
- Respect narrower instructions such as local only, no push, draft or no merge. Stop at the user's requested boundary.
- At handoff, report elapsed time, duplicate work and failed verification rounds when observed. Include token usage and cost only when the harness reports them.
