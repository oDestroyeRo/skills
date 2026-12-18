---
name: artifact-registry-troubleshooting
description: >-
  Diagnoses push, pull, authentication, permission, remote/virtual repository,
  and cleanup policy failures on Google Cloud Artifact Registry. Use when Docker
  or package manager calls (`docker`, `helm`, `pip`, `npm`, `mvn`, `apt`, `yum`)
  return 401, 403 (`Unauthenticated request` or `Permission denied`), 404
  (`MANIFEST_UNKNOWN`), 429, 502, or 504; when GKE (`ImagePullBackOff`), Cloud
  Run, Cloud Build, or Compute Engine fails to pull or push artifacts; when
  remote or virtual repositories fail upstream auth, VPC Service Controls, or
  priority routing; when cleanup policies fail to delete, keep unexpected
  versions, or produce no dry-run audit logs; or when validating a cleanup
  policy JSON file. Don't use for Artifact Analysis vulnerability scanning or
  SBOMs, Cloud Build build-step or trigger failures (or trigger setup via
  `cloud-build-basics`), GKE pod runtime crashes
  (`gke-workload-troubleshooting`), or CI/CD pipeline design
  (`google-cicd-pipeline-design`).
---

Resolve this entry point to its real path before following its links.

Read the complete [upstream skill](../../upstream/google/skills/cloud/artifact-registry-troubleshooting/SKILL.md) before doing the task.

Resolve `../../upstream/google/skills/cloud/artifact-registry-troubleshooting/SKILL.md` to its real path. Resolve the workflow's relative file references from that upstream file, so its scripts, references, and sibling skills stay together.

When it names another skill, select the entry from the same collection or read the matching file in [the upstream library](../../upstream/google).

For harness-specific tools, delegation, models, or settings, read the [harness adapter](../../docs/harnesses.md) and apply the section for the current harness.
