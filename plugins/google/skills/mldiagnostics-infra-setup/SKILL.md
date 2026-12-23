---
name: mldiagnostics-infra-setup
description: >-
  Sets up and audits Google Cloud ML Diagnostics infrastructure for TPU and GPU
  training workloads on GKE Standard, Slurm (Cluster Director), and Compute
  Engine VMs, covering Cluster Director APIs, least-privilege IAM, Cloud Logging
  Log Analytics, managed add-ons, node daemons, and optional OpenTelemetry
  routing. Use when enabling ML Diagnostics on a Google Cloud project or
  cluster, onboarding GKE/Slurm/VM fleets, or fixing missing ML Diagnostics
  charts, mldiagnostics-daemon or diagon-daemon 403 pull errors, or daemon
  heartbeat failures. Don't use for editing Python training code or SDK parameters, enriching Kubernetes
  workload manifests (JobSet, LeaderWorkerSet, RayJob), discovering runs (use
  mldiagnostics-mlrun-discovery), capturing live profiles (use
  mldiagnostics-profile-capture), importing .xplane.pb traces (use
  mldiagnostics-byo-profile), or diagnosing run failures and monitored events
  (use mldiagnostics-run-analysis).
---

Resolve this entry point to its real path before following its links.

Read the complete [upstream skill](../../upstream/google/skills/cloud/mldiagnostics-infra-setup/SKILL.md) before doing the task.

Resolve `../../upstream/google/skills/cloud/mldiagnostics-infra-setup/SKILL.md` to its real path. Resolve the workflow's relative file references from that upstream file, so its scripts, references, and sibling skills stay together.

When it names another skill, select the entry from the same collection or read the matching file in [the upstream library](../../upstream/google).

For harness-specific tools, delegation, models, or settings, read the [harness adapter](../../docs/harnesses.md) and apply the section for the current harness.
