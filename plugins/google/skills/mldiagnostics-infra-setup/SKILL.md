---
name: mldiagnostics-infra-setup
description: >-
  Audits and sets up Google Cloud ML Diagnostics project and cluster
  infrastructure: Cluster Director API enablement, least-privilege IAM roles,
  Cloud Logging _Default Observability Analytics (Log Analytics), multi-orchestrator
  daemon deployment on GKE Standard, Slurm (Cluster Director), and Compute
  Engine / Custom VMs, and optional OpenTelemetry collector routing. Use when
  onboarding a project, cluster, or VM fleet for ML Diagnostics or fixing
  missing charts, 403 artifact pull errors, or daemon heartbeat failures. Don't
  use for editing Python training code or ML Diagnostics SDK parameters,
  enriching Kubernetes workload manifests (JobSet, LeaderWorkerSet, RayJob),
  discovering existing runs (use mldiagnostics-mlrun-discovery), capturing
  on-demand profiles, or analyzing run failures.
---

Resolve this entry point to its real path before following its links.

Read the complete [upstream skill](../../upstream/google/skills/cloud/mldiagnostics-infra-setup/SKILL.md) before doing the task.

Resolve `../../upstream/google/skills/cloud/mldiagnostics-infra-setup/SKILL.md` to its real path. Resolve the workflow's relative file references from that upstream file, so its scripts, references, and sibling skills stay together.

When it names another skill, select the entry from the same collection or read the matching file in [the upstream library](../../upstream/google).

For harness-specific tools, delegation, models, or settings, read the [harness adapter](../../docs/harnesses.md) and apply the section for the current harness.
