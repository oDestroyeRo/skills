---
name: mldiagnostics-run-analysis
description: >-
  Summarizes failures, hangs, performance regressions, and automated XProf
  analysis reports for Google Cloud ML Diagnostics MachineLearningRuns across
  GKE, Slurm (Cluster Director), and Compute Engine / Custom workloads. Inspects
  monitored events and analyzerReports, runs user-triggered ON_DEMAND_ANALYSIS
  checks using gcloud alpha mldiagnostics, retrieves automated profile /analysis
  JSON reports, and routes deep trace or cluster triage to specialized tools.
  Use when diagnosing why an ML run failed, stalled, or slowed down, triggering
  an on-demand performance or slice-health check, or fetching an automated
  profile analysis summary. Don't use for discovering unknown run IDs or workload
  inventory (use mldiagnostics-mlrun-discovery), capturing live XProf traces
  (use mldiagnostics-profile-capture), importing standalone GCS traces (use
  mldiagnostics-byo-profile), cluster or daemon setup (use
  mldiagnostics-infra-setup), or raw trace timeline and HLO analysis in XProf
  UI.
---

Resolve this entry point to its real path before following its links.

Read the complete [upstream skill](../../upstream/google/skills/cloud/mldiagnostics-run-analysis/SKILL.md) before doing the task.

Resolve `../../upstream/google/skills/cloud/mldiagnostics-run-analysis/SKILL.md` to its real path. Resolve the workflow's relative file references from that upstream file, so its scripts, references, and sibling skills stay together.

When it names another skill, select the entry from the same collection or read the matching file in [the upstream library](../../upstream/google).

For harness-specific tools, delegation, models, or settings, read the [harness adapter](../../docs/harnesses.md) and apply the section for the current harness.
