---
name: mldiagnostics-byo-profile
description: >-
  Imports existing standalone XProf .xplane.pb traces from Cloud Storage or
  local disk into managed Cloud XProf as read-only Bring-Your-Own-Profile
  MachineLearningRuns (list_existing_sessions_only=true) using gcloud alpha
  mldiagnostics. Use when viewing existing GCS or local .xplane.pb traces in
  managed XProf without a live workload, staging local or bucket-root traces
  into a scanned GCS prefix, diagnosing empty scanned session lists, bucket-root
  or 30-second timeout edge cases, or P4SA storage permission errors, or tearing
  down imported BYO runs. Don't use for live on-demand, continuous, or snapshot
  profiling on active runs (use mldiagnostics-profile-capture), deep HLO or
  roofline trace analysis, discovering existing training runs (use
  mldiagnostics-mlrun-discovery), or cluster and daemon setup (use
  mldiagnostics-infra-setup).
---

Resolve this entry point to its real path before following its links.

Read the complete [upstream skill](../../upstream/google/skills/cloud/mldiagnostics-byo-profile/SKILL.md) before doing the task.

Resolve `../../upstream/google/skills/cloud/mldiagnostics-byo-profile/SKILL.md` to its real path. Resolve the workflow's relative file references from that upstream file, so its scripts, references, and sibling skills stay together.

When it names another skill, select the entry from the same collection or read the matching file in [the upstream library](../../upstream/google).

For harness-specific tools, delegation, models, or settings, read the [harness adapter](../../docs/harnesses.md) and apply the section for the current harness.
