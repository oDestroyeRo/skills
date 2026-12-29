# Using the shared skills

A **harness** runs the agent, discovers skills, and controls which tools the agent can use. After the shared rules, read only the sections for your harness and workflow. For setup and updates, see the [installation guide](native-install.md).

## Shared capabilities

- Resolve symlinks before following relative links. Read the upstream `SKILL.md` linked by the entry point. Resolve scripts and references from that upstream file's directory.
- Look up sibling skills in the same collection. For example, Codex, Claude Code, and OpenCode v2 name a native skill `pstack:tdd`. Folder installs call it `pstack-tdd`. If you cannot invoke a skill by name, its plugin's `catalog.json` gives the path within the upstream library.
- Map actions to the session's tools. Honor the user's model, effort, and approval settings. Bundles register skills only. If a workflow needs a missing tool, hook, delegate, or service, report which step is blocked and how that affects the result.

## T3 Code

T3 discovers skills through the selected provider. Follow the session's rules for native same-provider delegation. Use `delegate_task` for another provider, explicit model settings, background work, or a separate checkout. Read `orchestrator_capabilities` before the first call, pass saved settings through `target`, and follow the returned `next` instruction. Use only fallbacks the user has authorized.

## dstack workflows

Use `dstack:ticket-team` or `dstack-ticket-team` in the main T3 Code chat when the user explicitly asks to implement a specific GitHub or GitLab issue. It requires T3 delegation, two available models, and access to the issue and repository. The main chat coordinates the planner, builder, and checker and watches the pull or merge request.

Each role can recruit temporary specialists and choose fresh or inherited context where supported. No custom role installation is needed. The bundled `scripts/work.py` uses Python 3.9+ on macOS, Linux or WSL to manage tasks in `WORK.md` and searchable notes in `NOTES.md` under `~/.t3/ticket-checks/<project>-<ticket>/`. Use one directory on the ticket host and relay updates for helpers without access.

Completing the last prerequisite emits a wake event. The `scripts/wake.js` function can dispatch it in a T3 `functions.exec` call. Other providers use the same event with their messaging tools or a parent relay. The harness controls thread suspension, resumption and resource limits. Only `CHECKS.md` holds the acceptance criteria, builder evidence and independent verdicts.

Keep issue inspection read-only. Follow the user's delivery permissions for commits, pushes, opening a pull or merge request, merging, and issue closure. A request such as “implement issue #123 locally, no push” sets the stopping point. Installing dstack leaves the user's global agent instructions unchanged.

## Codex

Use the tool parameters and delegate roles exposed by Codex. A bundled `agents/openai.yaml` supplies skill metadata, including the default prompt. The session determines which roles you can spawn.

## Claude Code

For pstack, read `docs/harness/claude-code.md` in the entry point's upstream library for Cursor-to-Claude tool and model mappings.

## Pi

Delegation requires a subagent extension. Run `/reload` when installed skills are stale.

## Antigravity

Reload the CLI with `/skills reload`. Live symlink discovery remains unverified. If linked skills are missing, check the [Antigravity discovery paths](native-install.md#antigravity).

## OpenCode and Cursor

Use OpenCode's configured agents. Cursor recognizes pstack's tool names. Cursor Automations, Bugbot, and cloud agents require their respective services.

## DeepSeek Harness

Project and user skill folders override matching bundled skills. With `@deepseek-ai/dsh-tool-skill`, model-invocable entries appear in `<available_skills>` and user-invocable entries support `/<skill-name>`. The `sdk-minimal` preset needs skill loading enabled separately.

## pstack workflows

For `poteto-agent` or `comment-sicko`, pass the matching prompt from `upstream/pstack/agents/` in the pstack bundle to an available delegate. Report an independent review only if a delegate ran it.

## tstack workflows

PR workflows need an authenticated GitHub CLI (`gh`). The `pr-wait` helper needs Python 3. `council` and `sol-loop` need the requested delegates and models. Outside T3, use the native fallback when the workflow provides one. Check the user's authorization for each external action. `full-send` pushes, opens a PR, and merges it. `full-stop` leaves the PR open for the user to merge.

## Anthropic workflows

Use the dependencies named by the selected `cc` skill and adapt example output paths to the workspace. Folder installs use the `anthropic-` prefix.

## MongoDB workflows

Configure the MongoDB MCP server separately for skills that need database tools. See the [upstream setup guide](https://github.com/mongodb/agent-skills#installing-the-skills-directly).

## Google and Microsoft PostgreSQL workflows

For Google service integrations, use [Google's marketplace](https://github.com/google/skills). For skills that need a PostgreSQL connection, follow the [upstream plugin setup](https://github.com/microsoft/postgres-skills).
