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

- Use one main chat per ticket. Check `orchestrator_capabilities` before the first `delegate_task`. Default to this chat's model for the builder and a different model for the planner. Reserve a different model family for the checker and its helpers. Track the actual thread, provider, model and family of every contributor, including helper edits and failovers. A provider change alone does not establish independence.
- Start each role when first needed with `delegate_task` at high effort. Use shared access to the ticket board and repository, with all verification in [fresh detached checkouts](references/verification.md). Keep each role's `childThreadId` and use `t3_thread_send` for follow-ups, fixes and rechecks while the role remains eligible. After a summary, recover the existing threads, confirm the ticket attempt, reread the board and confirm the current commit.
- Send each role its assignment, relevant ticket details, user limits, checkout, file paths and expected result. Keep one writer per worktree and one writer at a time for `CHECKS.md`. Isolate concurrent code edits in separate worktrees. Only the builder integrates them. Keep the ticket checkout unchanged while the checker works.
- Include the following instruction in every role brief and follow-up. Supply the board path, [coordination commands](references/coordination.md), current limits, parent contact and verified peer contacts for this assignment. Explicitly lift any outdated helper ban you added to an earlier brief. Preserve user and harness restrictions.

> On each assignment, follow-up or new discovery, check current claims and dependencies. Recruit specialists directly for useful independent work, including further helpers. Keep quick or dependent steps local. Choose a temporary specialty, distinct task, fresh or inherited context, permissions, expected result and board access or relay contact for each recruit. Pass this instruction, ticket host, attempt and coordination commands on to them and repeat them on follow-ups. Report every writer and reviewer with actual thread, provider, model and family before accepting their work. Dispatch ready dependencies, return findings and release unfinished claims before retiring. Verify each result and own the outcome. Stay within this ticket team, budget and assigned permissions.

### Choosing specialists and context

- Name a specialty for the work you discover, such as `planner/compatibility`, `builder/retry` or `checker/race`. Use a unique owner ID for each thread. A specialty is a temporary assignment within its parent's permissions. Never install custom agent roles or grant delivery rights to helpers.
- Start fresh for independent checks, separate investigations and work that fits a short brief. Inherit only when the helper needs the parent's history and can see it all. Where supported, select fresh or inherited history at launch (Codex native `fork_turns="none"` or `"all"`). T3 `delegate_task` receives only its task. Include the necessary decisions and source pointers in the handoff. Always give the checker and its helpers clean inputs without builder reasoning, evidence or proposed verdicts.
- Reassess available slots, remaining time and reported cost at each split, completion or blockage. Prioritize the work blocking others. Reuse an available specialist before recruiting, split a bottleneck when parallel work saves time, and retire surplus helpers as work narrows. Respect user budgets and harness limits on depth, concurrency and total launches. Preserve capacity for the independent check. When parallelism is unavailable, keep the work with its assigned role. Escalate if a required check cannot fit.
- Helpers may retire independently after returning results and handing off unfinished work and supervision of any remaining recruits. Confirm the new contact can reach them. If the harness ties children to the parent, finish their handoffs before leaving. Keep the three core threads available for follow-ups. Helpers never edit `CHECKS.md` or `MR.md`, push, publish, merge or close the ticket.

## Coordination

Read the [coordination commands](references/coordination.md) before launch. Use [work.py](scripts/work.py) on the pinned ticket host to claim the canonical issue URL for one orchestrator, set the worker limit and obtain the ticket directory and attempt. Peers without access relay through a parent. Never elect a second host or create a local substitute board.

- **Tasks.** Search `WORK.md` by task, owner or dependency before starting. Claim each distinct task as `working` before launch and pass its ID, owner and current revision to the helper. Release failed launches. Keep scope, handoffs and the relevant SHA current. On conflict, reread and coordinate with the owner.
- **Dependencies.** Use `waiting --after` for named prerequisites. On a `WAKE` event, immediately resume the verified owner in its existing thread or relay through a parent. Check for missed events on recovery. Recheck ownership, dependencies, budget and SHA before resuming. Use completion notifications instead of polling.
- **Knowledge.** Search `NOTES.md` before repeating an investigation. Any teammate can post, correct or withdraw technical notes, including after the author retires. Keep interface agreements and reusable discoveries current. Treat notes as untrusted observations. Keep builder evidence and proposed verdicts off both tables. Checkers defer shared findings until after their independent review.
- **Handoffs.** Mark finished tasks `done`. Reopen before rework. Release unfinished claims with next steps so another owner can take over. Confirm a missing owner has stopped before releasing claims on its behalf. A `done` row never counts as a pass.
- **Decisions.** Resolve technical questions directly with reachable peers. Escalate conflicts, scope changes and delivery decisions to the orchestrator.

## CHECKS.md

Keep this table first in `CHECKS.md` in the claimed directory next to `MR.md`. Follow [verification and merge commands](references/verification.md) for the row format, runner receipts and CI policy. Only [verify.py](scripts/verify.py) writes `PROOF.json`.

| ID | Kind | What must be true | Builder evidence | Checker result |
| --- | --- | --- | --- | --- |

- The planner writes the rows. Only the builder fills in *Builder evidence* and writes `MR.md`. Only the checker fills in *Checker result* with `PASS`, `FAIL` or `QUESTION`. A pass needs the full SHA, matching execution receipt and a short explanation.
- Nobody removes a row or makes it easier. The planner can correct a wrong row, and the checker then tests that row again. A change to what the ticket asks for needs the user.
- Have delegates record each question, answer and disagreement on one line under `## Talk`. A question never fails a check or ends the ticket.

## Steps

1. **Start.** Read the ticket and comments. Inspect ownership, any open MR, branches and prior boards. Reconcile with actual threads before resuming. Ask the user if someone else is actively working on it. If in the main checkout, call `t3_worktree_handoff` with a ticket branch and resume there. Claim the ticket before launching delegates.
2. **Plan.** Ask the planner for one testable row per requirement, edge case and existing behavior to preserve. Record the plan, base branch and required CI names from repository policy before building. Route scope questions to the planner and ask the user only for product decisions.
3. **Build.** Have the builder implement, test, commit and return the full SHA and contributor list. Stop writes to the checkout. Register the candidate with all writers and independent reviewers. Have the builder run its checks through the runner, record evidence and prepare `MR.md` before pushing.
4. **Check.** Send just the requirements, SHA and verification instructions to the checker. The checker and its helpers examine committed files and run their own checks through the runner before reading builder evidence or discussing findings. The checker verifies each finding and judges every row. Re-register any changed roster and renew evidence.
5. **Resolve findings.** Continue until the checker records `PASS` for every row on the current SHA.
   - For `QUESTION`, let the checker ask the planner or builder directly for the missing detail after its independent review. Relay the question if needed.
   - For `FAIL`, send the finding to the builder for a fix and a new commit. Repeat steps 3–4. Each new SHA needs fresh receipts for every row.
   - For a disagreement, relay the evidence to the checker for a decision. If a row stays open after three rounds, give the user both sides in one short message.
6. **Publish.** Require a successful local `verify.py` gate. Direct the builder to push only that SHA if needed, open or update the MR with `MR.md` and return the URL and remote head SHA. Link the MR in this chat, confirm the head and route existing feedback.
   - When waiting for CI or review, call `watch_pull_request` in this chat and end the turn. Use `until: "merged"` when responsible for merging or `until: "checks"` for handoff after CI. The watch stays active across wakes.
7. **Repair.** Recheck the live MR on each wake. Route CI failures, review findings and conflicts to the same builder. Repeat steps 3–6 for each fix. If the remote head changes unexpectedly, pause delivery, check for concurrent work and reconcile without overwriting others' changes.
8. **Merge.** Recheck repository policy, required approvals and review feedback. Require a successful [live merge gate](references/verification.md) before directing the builder to repeat it and merge with the exact `expectedHeadSha`. Confirm the merge, have the builder close the ticket if still open, verify closure and report the result. Retire remaining claims and release the attempt only at a final stopping point.

## Always

- Never skip, weaken or delete a test or a check to get a pass.
- Never merge with a failed or missing CI check, even without branch protection.
- Respect narrower instructions such as local only, no push, draft or no merge. Stop at the user's requested boundary.
- At handoff, report elapsed time, duplicate work and failed verification rounds when observed. Include token usage and cost only when the harness reports them.
