---
name: mldiagnostics-profile-capture
description: >-
  Profiles active TPU and GPU training workloads on GKE, Slurm (Cluster
  Director), and Compute Engine VMs using managed Cloud XProf and gcloud alpha
  mldiagnostics: triggers live on-demand XProf captures, manages Preview
  continuous profiling sweeps and snapshots, and troubleshoots failed captures.
  Use when profiling a running JAX, PyTorch, or TorchTPU job, taking a live
  XProf trace or continuous snapshot, or fixing missing profiler targets,
  port 9999 errors, or FAILED_PRECONDITION capture errors. Don't use for
  discovering ML runs without a capture request (use
  mldiagnostics-mlrun-discovery), importing existing GCS or local .xplane.pb
  traces (use mldiagnostics-byo-profile), diagnosing run failures, hangs, or
  monitored events (use mldiagnostics-run-analysis), deep HLO or roofline trace
  analysis, cluster or daemon setup (use mldiagnostics-infra-setup), or SDK code
  edits.
---

Resolve this entry point to its real path before following its links.

Read the complete [upstream skill](../../upstream/google/skills/cloud/mldiagnostics-profile-capture/SKILL.md) before doing the task.

Resolve `../../upstream/google/skills/cloud/mldiagnostics-profile-capture/SKILL.md` to its real path. Resolve the workflow's relative file references from that upstream file, so its scripts, references, and sibling skills stay together.

When it names another skill, select the entry from the same collection or read the matching file in [the upstream library](../../upstream/google).

For harness-specific tools, delegation, models, or settings, read the [harness adapter](../../docs/harnesses.md) and apply the section for the current harness.
