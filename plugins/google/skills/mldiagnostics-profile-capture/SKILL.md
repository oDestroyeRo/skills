---
name: mldiagnostics-profile-capture
description: >-
  Captures live on-demand XProf profiles, starts or stops Preview continuous
  profiling sweeps, takes continuous profiling snapshots, and troubleshoots
  live capture or target failures for active Google Cloud ML Diagnostics runs
  across GKE, Slurm (Cluster Director), and Compute Engine / Custom workloads
  using gcloud alpha mldiagnostics. Use when triggering an on-demand profile
  capture, managing a continuous profiling sweep, taking a snapshot from an
  active sweep, or diagnosing missing targets, port 9999 errors, or failed
  captures on an active run. Don't use for listing or discovering ML runs
  without a capture request (use mldiagnostics-mlrun-discovery), importing
  existing Cloud Storage or local .xplane.pb traces into BYO runs, analyzing
  profile bottlenecks or monitored events, cluster or daemon installation (use
  mldiagnostics-infra-setup), or framework SDK code edits.
---

Resolve this entry point to its real path before following its links.

Read the complete [upstream skill](../../upstream/google/skills/cloud/mldiagnostics-profile-capture/SKILL.md) before doing the task.

Resolve `../../upstream/google/skills/cloud/mldiagnostics-profile-capture/SKILL.md` to its real path. Resolve the workflow's relative file references from that upstream file, so its scripts, references, and sibling skills stay together.

When it names another skill, select the entry from the same collection or read the matching file in [the upstream library](../../upstream/google).

For harness-specific tools, delegation, models, or settings, read the [harness adapter](../../docs/harnesses.md) and apply the section for the current harness.
