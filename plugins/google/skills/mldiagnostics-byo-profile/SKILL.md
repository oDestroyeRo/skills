---
name: mldiagnostics-byo-profile
description: >-
  Opens and imports existing standalone XProf .xplane.pb trace files from Cloud
  Storage (GCS) or local disk into managed Cloud XProf as Bring-Your-Own-Profile
  (BYO) runs using gcloud alpha mldiagnostics. Use when viewing offline TPU or
  GPU .xplane.pb traces in managed XProf without a live workload, staging local
  or bucket-root traces into a scanned GCS prefix, fixing empty scanned session
  lists, 30-second timeouts, or P4SA GCS permission errors, or cleaning up
  imported BYO runs. Don't use for live profiling on active training runs (use
  mldiagnostics-profile-capture), failure, hang, or automated profile analysis
  (use mldiagnostics-run-analysis), deep HLO/roofline analysis, discovering
  existing training runs (use mldiagnostics-mlrun-discovery), or cluster and
  daemon setup (use mldiagnostics-infra-setup).
---

Resolve this entry point to its real path before following its links.

Read the complete [upstream skill](../../upstream/google/skills/cloud/mldiagnostics-byo-profile/SKILL.md) before doing the task.

Resolve `../../upstream/google/skills/cloud/mldiagnostics-byo-profile/SKILL.md` to its real path. Resolve the workflow's relative file references from that upstream file, so its scripts, references, and sibling skills stay together.

When it names another skill, select the entry from the same collection or read the matching file in [the upstream library](../../upstream/google).

For harness-specific tools, delegation, models, or settings, read the [harness adapter](../../docs/harnesses.md) and apply the section for the current harness.
