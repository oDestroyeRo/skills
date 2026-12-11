---
name: pathways-workload
description: >-
  Debugs failed, crashing, slow, or hung Pathways on Cloud workloads (JAX
  training or inference on Cloud TPU in GKE, run as a JobSet, PathwaysJob, or
  LeaderWorkerSet). Use when a Pathways workload fails to start, crashes,
  restarts, slows down, or hangs; when elastic training recovery, in-memory
  Snapshotter restores, or Suspend-Resume with colocated Python fail; or when
  troubleshooting IFRT proxy or ALTS handshake errors, multi-slice MXLA latency
  spikes, DEADLINE_EXCEEDED lost connection to peer, host OOM kills, persistent
  compilation cache errors, ImagePullBackOff, or JAX and Pathways version
  mismatches. Don't use for GKE workloads that don't use Pathways, or for
  creating clusters or deploying new Pathways workloads.
---

Resolve this entry point to its real path before following its links.

Read the complete [upstream skill](../../upstream/google/skills/cloud/pathways-workload/SKILL.md) before doing the task.

Resolve `../../upstream/google/skills/cloud/pathways-workload/SKILL.md` to its real path. Resolve the workflow's relative file references from that upstream file, so its scripts, references, and sibling skills stay together.

When it names another skill, select the entry from the same collection or read the matching file in [the upstream library](../../upstream/google).

For harness-specific tools, delegation, models, or settings, read the [harness adapter](../../docs/harnesses.md) and apply the section for the current harness.
