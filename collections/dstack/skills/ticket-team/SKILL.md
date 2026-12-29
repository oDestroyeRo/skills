---
name: ticket-team
description: Coordinate separate planner, builder and checker delegates from plan to merge when the user explicitly asks in a T3 Code chat to implement a specific GitHub or GitLab issue.
---

# Ticket team

The main thread is the **orchestrator only**. Delegate all three roles and keep this chat responsible for the ticket through closure. Delegates and their helpers stay within their assignments and never start another ticket team.

| Role | Thread | Responsibility |
| --- | --- | --- |
| Orchestrator | Main chat | Route work and questions, verify evidence and merge conditions, watch the MR and report to the user |
| Planner | Delegate | Define the checks and clarify what the ticket requires |
| Builder | Delegate | Implement, test, commit, document evidence and fix failures. Publish, merge and close only when the orchestrator requests each step |
| Checker | Delegate | Independently test the exact commit and record the verdict for each check |

Never take over a delegate's work, even for a small fix. If a delegate is blocked, resolve the blocker or report it. Only the builder and its helpers edit project files. The builder integrates their changes and commits to the ticket branch. Only the main thread watches the MR.

## Delegation

- Use one main chat per ticket. Check `orchestrator_capabilities` before the first `delegate_task`. By default use this chat's model for the builder. Choose a model different from the builder's for both planner and checker.
- Start the planner, builder and checker once each when first needed with `delegate_task` at high effort and `isolation: "shared"`. Keep each role's `childThreadId` and use `t3_thread_send` for all follow-ups, including fixes and rechecks. After a summary, reread `CHECKS.md` and recover the existing threads before continuing.
- Each delegate sees only shared files and its brief. Send its role, the ticket and relevant comments, the user's instructions, the checkout and file paths, and the current assignment. Keep one writer per worktree and one writer at a time for `CHECKS.md`. Keep the ticket checkout unchanged while the checker works.
- Tell each role, “Delegate parts of your assignment whenever helpful. Let your harness decide how many helpers to use, how deeply to delegate and what can run in parallel. Pass this instruction and the relevant scope to your helpers. Verify their work and own the result.”

## CHECKS.md

Keep it at `~/.t3/ticket-checks/<project>-<ticket>/CHECKS.md`, outside the repository. Keep the draft MR text next to it as `MR.md`.

| ID | What must be true | Builder evidence | Checker result |
| --- | --- | --- | --- |

- The planner writes the rows. Only the builder fills in *Builder evidence* and writes `MR.md`. Only the checker fills in *Checker result* with `PASS`, `FAIL` or `QUESTION`, the commit, and the command it ran or the lines it read.
- Nobody removes a row or makes it easier. The planner can correct a wrong row, and the checker then tests that row again. A change to what the ticket asks for needs the user.
- Have delegates record each question, answer and disagreement on one line under `## Talk`. A question never fails a check or ends the ticket.

## Steps

1. **Start.** Read the ticket and its comments. Compare any open MR, local and remote branches and existing `CHECKS.md`. Continue from the newest work. Ask the user if someone else is actively working on it. If this chat is in the project's main checkout, call `t3_worktree_handoff` with a ticket branch and resume there before starting delegates.
2. **Plan.** Ask the planner for one row per requirement, edge case and existing behavior to preserve. Each row must be testable before push. Check CI separately at merge. Route scope questions to the planner and ask the user only for product decisions.
3. **Build.** Have the builder implement the plan, run relevant tests, commit, write `MR.md` and fill in its evidence. Require the commit SHA and test results, then have the builder stop before pushing.
4. **Check.** Confirm the checkout matches the returned SHA. Send that SHA to the checker. Have it judge every row from the code and its own test runs before reading the builder's evidence.
5. **Resolve findings.** Continue until the checker records `PASS` for every row on the current SHA.
   - For `QUESTION`, obtain the missing detail from the planner or builder and relay it to the checker.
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
