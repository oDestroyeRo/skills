---
name: secops-logging-best-practices
description: >-
  Configures and audits practitioner event logging and priority SIEM ingestion
  baselines for Google SecOps (DoD/NSA/CISA Priority Logs, NSA DoW OT Zero Trust
  CSI_HARDENING_OT_WITH_ZT, Joint CSI 2024, CSA 250204 Network Appliances,
  ASD/ACSC WELF, DISA CC/CSP SRG V1R7 IL4/IL5/IL6, CISA BOD 25-01 and SCuBA).
  Use when configuring or auditing Windows WEF and Sysmon, WELF SACL noise
  pruning, Linux AuditD, Debian 12 rsyslog/systemd-journald dual emission,
  Bindplane OP collector sizing and routing, Kubernetes audit-policy.yaml, OT
  Engineering Workstations (EWS), WireGuard dump key redaction, or non-EDR
  network appliances and server BMCs. Don't use for SIEM storage tiering or OTTL
  data pipeline architecture, authoring YARA-L 2.0 detection rules (use
  secops-detection-engineering), proactive threat hunting (use secops-hunt), or
  alert triage (use secops-triage).
---

Resolve this entry point to its real path before following its links.

Read the complete [upstream skill](../../upstream/google/skills/cloud/secops-logging-best-practices/SKILL.md) before doing the task.

Resolve `../../upstream/google/skills/cloud/secops-logging-best-practices/SKILL.md` to its real path. Resolve the workflow's relative file references from that upstream file, so its scripts, references, and sibling skills stay together.

When it names another skill, select the entry from the same collection or read the matching file in [the upstream library](../../upstream/google).

For harness-specific tools, delegation, models, or settings, read the [harness adapter](../../docs/harnesses.md) and apply the section for the current harness.
