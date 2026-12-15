---
name: bigquery-search
description: >-
  Manages and queries BigQuery AI indexes (CREATE AI INDEX, DROP AI INDEX) for
  semantic search across one or more text columns. Use when finding BigQuery
  rows by meaning rather than exact words, checking AI index status, coverage,
  or metadata (INFORMATION_SCHEMA.AI_INDEXES, AI_INDEX_COLUMNS), or writing
  AI.SEARCH queries on AI-indexed tables. Don't use for AI.SEARCH on tables
  with an AI.EMBED generated column (use bigquery-ai-ml, which owns AI.SEARCH
  on AI.EMBED columns and VECTOR_SEARCH; this skill is only for CREATE AI
  INDEX); for SEARCH() keyword lookups (use bigquery-optimization); or for
  finding datasets and tables.
---

Resolve this entry point to its real path before following its links.

Read the complete [upstream skill](../../upstream/google/skills/cloud/bigquery-search/SKILL.md) before doing the task.

Resolve `../../upstream/google/skills/cloud/bigquery-search/SKILL.md` to its real path. Resolve the workflow's relative file references from that upstream file, so its scripts, references, and sibling skills stay together.

When it names another skill, select the entry from the same collection or read the matching file in [the upstream library](../../upstream/google).

For harness-specific tools, delegation, models, or settings, read the [harness adapter](../../docs/harnesses.md) and apply the section for the current harness.
