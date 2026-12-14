---
name: compute-mig-healthcheck-troubleshooting
description: >-
  Diagnoses and resolves Google Compute Engine Managed Instance Group (MIG)
  health check failures, autohealing recreate loops, probe timeouts, slow-boot
  initial delay terminations, and unhealthy instance states (UNHEALTHY,
  TIMEOUT, UNKNOWN). Use ONLY when Compute Engine MIG VMs are repeatedly
  recreated by autohealing, report failing detailedHealthState values, fail
  HTTP/HTTPS/HTTP2/TCP/SSL/gRPC health checks shared with or separate from Load
  Balancer Backend Services, or drop Google health check probe CIDR ranges at
  VPC firewall rules. DO NOT read or use for Google Kubernetes Engine (GKE) Pod
  liveness/readiness/startup probes, MIG autoscaler replica, quota, or zonal
  capacity limits without health check failures (use
  compute-mig-autoscaling-troubleshooting or
  compute-resource-availability-troubleshooting), or standalone single-VM host
  maintenance reboots (use compute-host-events-troubleshooting).
---

Resolve this entry point to its real path before following its links.

Read the complete [upstream skill](../../upstream/google/skills/cloud/compute-mig-healthcheck-troubleshooting/SKILL.md) before doing the task.

Resolve `../../upstream/google/skills/cloud/compute-mig-healthcheck-troubleshooting/SKILL.md` to its real path. Resolve the workflow's relative file references from that upstream file, so its scripts, references, and sibling skills stay together.

When it names another skill, select the entry from the same collection or read the matching file in [the upstream library](../../upstream/google).

For harness-specific tools, delegation, models, or settings, read the [harness adapter](../../docs/harnesses.md) and apply the section for the current harness.
