# Shared agent skills

One library for **T3 Code, Codex, Claude Code, Pi, Antigravity, OpenCode, Cursor, and DeepSeek Harness**, with updates from [Matt Pocock's skills](https://github.com/mattpocock/skills), [pstack](https://github.com/cursor/plugins/tree/main/pstack), [tstack](https://github.com/t3dotgg/tstack), [Anthropic's redistributable skills](https://github.com/anthropics/skills), [MongoDB's skills](https://github.com/mongodb/agent-skills), [Google's skills](https://github.com/google/skills), [Microsoft's PostgreSQL skills](https://github.com/microsoft/postgres-skills), [Cloudflare's skills](https://github.com/cloudflare/skills), and [vinext's migration skill](https://github.com/cloudflare/vinext/tree/main/.agents/skills/migrate-to-vinext).

Upstream files stay together with their references, scripts, agent prompts, and licenses. Native Codex, Claude Code, and OpenCode v2 plugins use qualified names such as `pstack:tdd` and `mattpocock:tdd`. Folder installs use names such as `mattpocock-tdd` and `pstack-tdd` so both skills can coexist in a shared directory. The installer and bundle generator use Python **3.9+** and Git on macOS or Linux without third-party Python packages. OpenCode's and DeepSeek Harness's package and adapter checks use Node.js **22+**.

## Install

The native marketplace includes **mattpocock**, **pstack**, **tstack**, **dstack**, **cc**, **mongodb**, **google**, **postgres**, **cloudflare**, and **vinext**. Each plugin lives in its own `plugins/<name>/` folder. Install the collections you want using the [native installation guide](docs/native-install.md). It covers Claude Code, Codex, Cursor, Pi, OpenCode v2, Antigravity, DeepSeek Harness, and T3 Code. The [publishing guide](docs/native-publishing.md) covers versions, validation, and separate release artifacts.

**dstack** includes [ticket-team](collections/dstack/skills/ticket-team/SKILL.md) for T3 Code. When you explicitly ask to implement a specific GitHub or GitLab issue, peers claim tasks from a shared board, follow up as dependencies clear and verify changes independently. Independent work [automatically uses available linked machines](collections/dstack/skills/ticket-team/references/scheduling.md#assign-independent-work) with a matching project. Coordination and verification stay on one designated host. Use `dstack:ticket-team` with native plugins or `dstack-ticket-team` with folder installs. See the [T3 requirements](docs/harnesses.md#dstack-workflows) for delegation and delivery permissions.

Use the folder installer below to link plugin skills from one checkout across harnesses:

Clone this repository, then run:

```sh
python3 scripts/skills.py check
python3 scripts/skills.py install --agent t3 --global
```

The T3 profile covers its Codex, Claude Code, Pi, Antigravity, OpenCode, and Cursor provider directories. Use `--agent all` to include DeepSeek Harness as well, or choose native harnesses individually:

```sh
python3 scripts/skills.py install --agent codex --agent claude-code --global
python3 scripts/skills.py install --agent deepseek-harness --global
python3 scripts/skills.py install --agent all --project /path/to/your/project
```

Refresh the harness's skill picker or start a new session. Choose an exported name such as `pstack-poteto-mode` or `mattpocock-code-review`. Invocation syntax varies by harness; T3 exposes skills through its picker. Run `python3 scripts/skills.py list` for the full list.

Existing skills are preserved. A conflicting name stops installation before links are created. If your harness uses a custom config directory, install directly into its skill directory:

```sh
python3 scripts/skills.py install --directory /custom/config/skills
```

The installer remembers target directories in ignored `.cache/installations.json`. Updates add new links and remove obsolete links owned by this checkout. Keep the checkout in place; moving or deleting it breaks its installed links. To uninstall, remove only the links pointing to this checkout and remove that destination from `.cache/installations.json` so a later update does not restore them.

For folder installations from an older checkout, pull this repository before running its updated installer:

```sh
git pull --ff-only
python3 scripts/skills.py update
```

The updated installer retargets remembered links to skill entries generated in `.cache/skill-files/`. A manual `sync` also removes an unchanged legacy root folder and migrates remembered links. Local edits stop that migration for review.

## Automatic updates

There are two update steps:

1. **Upstream → this repository.** The [daily workflow](.github/workflows/sync-upstream.yml) fetches all configured upstream branches, validates them, runs tests, and commits changed snapshots and entry points, then publishes the versioned plugin bundles. It also supports **Run workflow**. It becomes active after these files are pushed to the repository's default branch with Actions enabled. The bot needs permission to push; protected branches may require adapting this to your contribution policy.
2. **This repository → each machine.** Run the command below from a scheduler on each machine. It fast-forwards the checkout's tracking branch, validates the library, and refreshes all remembered installations. Existing skill links then see the updated source.

```sh
python3 scripts/skills.py update
```

For example, add a daily job with `crontab -e`, replacing both absolute paths with your checkout and Python executable (`command -v python3`). Quote paths containing spaces:

```cron
35 9 * * * /absolute/path/to/python3 /absolute/path/to/skills/scripts/skills.py update >> /absolute/path/to/skills/.cache/update.log 2>&1
```

Use a clone of the repository's default branch for this job. The updater preserves tracked local changes and refuses a merge or rebase. Schedulers and global harness installations are opt-in; creating this repository does not enable them on your computer. Current sessions may need a reload; see the [harness notes](docs/harnesses.md).

## Maintain the library

```sh
# Fetch current upstream revisions directly into this checkout.
python3 scripts/skills.py sync

# Re-fetch exactly the revisions recorded in the lock file.
python3 scripts/skills.py sync --locked

# Verify snapshots, generated entry points, and reference paths.
python3 scripts/skills.py check

# Build versioned native packages and standalone ZIP/tar.gz artifacts.
python3 scripts/skills.py package --archive

# Run isolated integration tests without touching your installed skills.
python3 -m unittest discover -s tests -v
```

Edit dstack skills in [collections/dstack/skills/](collections/dstack/skills/). Add each new skill in its own directory with a `SKILL.md` file. Run `python3 scripts/skills.py package` and `python3 scripts/skills.py check` to rebuild and verify the plugins offline. Both `sync` and `sync --locked` read dstack from the checkout. The root `sources.lock.json` pins only Git upstreams.

Local collections ship their entire directory, including untracked resources. Keep private files outside it. Packaging stops if it finds a Git directory, a local environment file, `node_modules`, `.cache`, or `__pycache__`. You can include an `.env.example` template.

`sources.json` owns local collection paths, upstream URLs, branches, package roots, and skill manifests. Each sync reads the current upstream plugin manifest to discover its published skills. New skills and newly published categories are included automatically; removed or unpublished skills lose their exports and managed installation links. A rename is handled as a removal and an addition. An empty collection is allowed, and unrelated installed skills stay in place. Sources without a plugin manifest can use explicit `skill_roots` instead.

Matt's manifest currently publishes the stable engineering and productivity collections. tstack has no plugin manifest, so its `skills/` directory is discovered directly on every sync. `sources.lock.json` records exact commits, path selections, and content hashes. An upstream commit that leaves a snapshot unchanged keeps the recorded commit and the package version.

Each plugin keeps its source skill tree, supporting resources, guides, manifests, and licenses in `plugins/<name>/upstream/<source>/`. `exclude_paths` in `sources.json` omits upstream release tooling and contributor files on every sync. All selected paths are relative to that source's `root`. Retained files keep their original contents and layout. Each plugin has one skill catalog in `catalog.json` and native entries in `skills/`. The folder installer generates prefixed entries in its cache. Release archives include prefixed entries for Pi, Cursor, and Antigravity.

For a monorepo, set `include_paths` to the files and directories to archive. The vinext plugin includes `.agents/skills/migrate-to-vinext/` and the root MIT license. This keeps the framework source and maintainer-only workflows out of the bundle. Sync picks up changes within those paths automatically. Review any new public skills before adding their paths.

Anthropic's source uses a `license_filter` with approved license-file SHA256 hashes. Sync archives only approved skill folders and the configured attribution notices. New skills with approved terms are included automatically; missing or changed licenses are omitted and recorded in `sources.lock.json`. At the current revision, 14 Apache 2.0 skills are included. `docx`, `pdf`, `pptx`, and `xlsx` prohibit redistribution, and `doc-coauthoring` has no license file, so those five are excluded. Review new terms before adding a license hash. See the [upstream document license](https://github.com/anthropics/skills/blob/main/skills/docx/LICENSE.txt).

`name_overrides` shortens selected exported names to meet the 64-character limit while preserving their upstream paths. `description_overrides` can shorten an exported description without changing the original skill. Anthropic's `claude-api` entry uses this to stay within the 1024-character skill description limit.

MongoDB's source discovers `skills/` directly and preserves its Apache 2.0 license, references, and scripts. The `mongodb` plugin is a community mirror of those skills. The collection prefix applies to upstream names that already start with `mongodb-`, so exported names include `mongodb-mongodb-query-optimizer` and `mongodb-mongodb-schema-design`. These packages install skills only. Configure the MongoDB MCP server separately when a workflow needs it. See the [MongoDB runtime notes](docs/harnesses.md#mongodb-workflows).

Local edits to snapshots or generated skills stop a sync so custom work is preserved. Sync fetches Git sources and validates exports from all collections before publishing a new library. Failed downloads or invalid manifests leave the previous snapshots and exports in place.

To add a collection, register one source in `sources.json` and one plugin in `distribution.json`. For a collection maintained here, set `local_path` to its directory under `collections/` and include only files intended for distribution. For an external collection, specify a Git repository, ref, and root. A local Git repository can use a `file:///absolute/path/to/repo` source URL. Review and commit any generated updates through your normal process. The `sync` command never commits or pushes. Use `update` on installed machines.

Every sync also rebuilds each native plugin folder and its marketplace entries. A changed skill set or package input increments the release version; an unchanged build keeps it. Additions and removals update their own collection's bundle. All bundles contain regular files and preserve the source layout. The root npm file is a private development workspace with no combined skill package.

## Compatibility and verification

The folder installer and native packages open the same upstream workflows. Both methods use the available tools of the current harness. Some pstack and tstack workflows need subagents, selected models, services, or other plugins. tstack's PR workflows also need an authenticated GitHub CLI, and its PR wait helper needs Python 3. The [harness adapter](docs/harnesses.md) describes those boundaries and how T3 delegation fits. Existing plugin installations may also expose duplicate workflows under their original names.

The tests exercise real local Git repositories, source advances, locked revisions, update failures, protected local edits, file references, name collisions, and isolated installs for every profile. `check` verifies the actual library. These checks establish filesystem and updater behavior; live discovery and every upstream workflow across all installed harness versions still need client-level verification. In particular, Antigravity's documented discovery paths are used, but its symlink discovery has not been exercised in a running client.

The [harness notes](docs/harnesses.md) and [installation guide](docs/native-install.md) link to official documentation. Upstream license notices remain in [Matt's snapshot](plugins/mattpocock/upstream/mattpocock/LICENSE), [pstack's snapshot](plugins/pstack/upstream/pstack/LICENSE), [tstack's snapshot](plugins/tstack/upstream/tstack/LICENSE), [Anthropic's bundle notice index](plugins/cc/THIRD_PARTY_NOTICES.md), [MongoDB's snapshot](plugins/mongodb/upstream/mongodb/LICENSE), [Google's Apache-2.0 license](plugins/google/upstream/google/LICENSE), [Microsoft's MIT license](plugins/postgres/upstream/postgres/LICENSE), [Cloudflare's Apache-2.0 license](plugins/cloudflare/upstream/cloudflare/LICENSE), and [vinext's MIT license](plugins/vinext/upstream/vinext/LICENSE). Those terms govern their respective content and assets.

This repo's code and packaging use the [MIT license](LICENSE).
