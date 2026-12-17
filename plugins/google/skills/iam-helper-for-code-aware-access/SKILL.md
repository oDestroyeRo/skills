---
name: iam-helper-for-code-aware-access
description: >-
  Scans a user's Python code, including ADK agents, for the Google Cloud API
  calls it makes and derives the IAM permissions needed to run it. Can return a
  list of permissions, a list of roles, a partial allow policy, or Terraform
  IAM bindings. Use when the user asks what permissions, roles, or allow policy
  their specific app, repo, file, commit, or service account needs, or whether
  existing grants match what the code uses. Don't use for general IAM questions
  that don't point at the user's own code. Don't use for code scanning unrelated
  to IAM roles, permissions, or allow policies.
---

Resolve this entry point to its real path before following its links.

Read the complete [upstream skill](../../upstream/google/skills/cloud/iam-helper-for-code-aware-access/SKILL.md) before doing the task.

Resolve `../../upstream/google/skills/cloud/iam-helper-for-code-aware-access/SKILL.md` to its real path. Resolve the workflow's relative file references from that upstream file, so its scripts, references, and sibling skills stay together.

When it names another skill, select the entry from the same collection or read the matching file in [the upstream library](../../upstream/google).

For harness-specific tools, delegation, models, or settings, read the [harness adapter](../../docs/harnesses.md) and apply the section for the current harness.
