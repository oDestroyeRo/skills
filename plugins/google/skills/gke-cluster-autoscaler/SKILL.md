---
name: gke-cluster-autoscaler
description: >-
  Trigger on mention of GKE Cluster Autoscaler, node autoscaling, node pool auto-creation / node auto-provisioning, Cluster Autoscaler visibility logs (`cluster-autoscaler-visibility`, `noScaleUp`, `no.scale.up.in.backoff`, `noScaleDown`), Cloud Monitoring autoscaler metrics (`kubernetes.io/autoscaler/*`, `*_per_ccc`, `k8s_entity`, `metric.labels.reason`), scale-up backoff cooldown timers, `CapacityQuota`, or `CapacityBuffer`. Provides guidance on enabling and optimizing Cluster Autoscaler, best practices, and troubleshooting nodes not scaling up or down, zonal stockouts, backoff durations, and capacity buffers. Do not use for ComputeClass YAML generation or priority ladder authoring (defer to gke-compute-classes skill).
---

Resolve this entry point to its real path before following its links.

Read the complete [upstream skill](../../upstream/google/skills/cloud/gke-cluster-autoscaler/SKILL.md) before doing the task.

Resolve `../../upstream/google/skills/cloud/gke-cluster-autoscaler/SKILL.md` to its real path. Resolve the workflow's relative file references from that upstream file, so its scripts, references, and sibling skills stay together.

When it names another skill, select the entry from the same collection or read the matching file in [the upstream library](../../upstream/google).

For harness-specific tools, delegation, models, or settings, read the [harness adapter](../../docs/harnesses.md) and apply the section for the current harness.
