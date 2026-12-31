import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { runInNewContext } from "node:vm";

const scripts = new URL("../collections/dstack/skills/ticket-team/scripts/", import.meta.url);
const work = fileURLToPath(new URL("work.py", scripts));
const verify = fileURLToPath(new URL("verify.py", scripts));
const source = await readFile(new URL("merge.js", scripts), "utf8");
const mergeVerified = runInNewContext(source + "\nmergeVerified");

test("T3 merge requires live evidence from the detached runner and the full MR checks", async t => {
  const cwd = await mkdtemp(join(tmpdir(), "ticket merge's fixture-"));
  t.after(() => rm(cwd, { recursive: true, force: true }));
  const env = { ...process.env, HOME: cwd, GIT_CONFIG_GLOBAL: "/dev/null", GIT_CONFIG_NOSYSTEM: "1" };
  delete env.NODE_TEST_CONTEXT; // The fixture launches its own Node test runner.
  const run = (...args) => execFileSync(args[0], args.slice(1), { cwd, env, encoding: "utf8" }).trim();
  const repository = "team/sub/demo";
  const ticket = "https://gitlab.example/" + repository + "/-/issues/3";
  const host = env.DSTACK_TICKET_HOST = run("python3", work, "--host-id");
  const claim = JSON.parse(run("python3", work, ticket, "--start", "--limit", "2"));
  const attempt = env.DSTACK_ATTEMPT = claim.run.attempt;
  const table = join(claim.directory, "CHECKS.md");
  const write = (implementation, independent) => writeFile(table,
    "| ID | Kind | What must be true | Implementation evidence | Independent result |\n" +
    "| --- | --- | --- | --- | --- |\n| A | test | committed code passes | " + implementation + " | " + independent + " |\n");
  await write("", "");
  run("git", "init", "-q", "-b", "main");
  env.GIT_SSH_VARIANT = "ssh";
  env.GIT_SSH_COMMAND = "sh -c 'exec git-upload-pack .'";
  run("git", "remote", "add", "origin", "git@gitlab.example:" + repository + ".git");
  const commit = message => run("git", "-c", "user.name=fixture", "-c", "user.email=fixture@example.invalid",
    "commit", "-qm", message, "--allow-empty");
  commit("base");
  const base = run("git", "rev-parse", "HEAD");
  run("git", "checkout", "-qb", "feature");
  await writeFile(join(cwd, "test.mjs"), 'import { test } from "node:test"; test("committed", () => {});');
  run("git", "add", "test.mjs");
  commit("test");
  const sha = run("git", "rev-parse", "HEAD");
  const check = (...args) => run("python3", verify, ticket, ...args);
  check("plan", "--base", "main", "--delivery", "merge", "--policy", "branch rules", "--required", "unit",
    "--related", "test.mjs");
  check("candidate", sha, "--base-sha", base, "--changed-by", "a", "provider1", "gpt-6", "gpt",
    "--verify-with", "b", "provider2", "gemini-4", "gemini");
  const receipt = thread => check("run", sha, thread, "A", "--", process.execPath, "--test",
    "--test-reporter=junit", "--test-reporter-destination={junit}", "test.mjs").split(" ").at(-1);
  await write(sha + " " + receipt("a") + " node", "");
  const id = receipt("b");
  const revision = JSON.parse(check("brief", sha)).review_revision;
  execFileSync("python3", [verify, ticket, "submit", sha, "b", revision],
    { cwd, env, input: JSON.stringify({ A: "PASS " + id + " node" }) });
  const input = { verify, ticket, host, attempt, repository, number: 4, sha, method: "squash" };
  const pr = {
    repository, number: 4, url: "https://gitlab.example/" + repository + "/-/merge_requests/4",
    headSha: sha, baseBranch: "main", state: "open", mergeability: "mergeable", isDraft: false,
    checks: { pending: 0, failed: [], passed: 1 }, unresolvedThreads: 0,
    checkRuns: [{ name: "unit", status: "success", description: "it's ready" }],
  };
  const merges = [];
  let first = pr;
  let page = pr;
  const tools = {
    exec_command: ({ cmd }) => {
      const { status, stdout, stderr } = spawnSync("sh", ["-c", cmd], { env, cwd, encoding: "utf8" });
      return { exit_code: status, output: stdout + stderr };
    },
    mcp__t3_code__pull_request_read: ({ cursor }) => ({
      structuredContent: cursor === "all" ? page : { ...first, passedAndSkippedRunsCursor: "all", checkRuns: [] },
    }),
    mcp__t3_code__pull_request_merge: args => merges.push(args),
  };
  assert.equal((await mergeVerified(tools, input)).expectedHeadSha, sha);
  const deliver = () => mergeVerified(tools, { ...input, merge: true });
  first = { ...pr, baseBranch: "release" };
  await assert.rejects(deliver, /target changed/);
  first = pr;
  for (const change of [{ behindBy: 1 }, { baseSha: "changed" }, { headSha: "new" }, { repository: "wrong" }, { unresolvedThreads: 1 },
    { passedAndSkippedRunsCursor: "again" }, { checkRuns: [{ name: "different", status: "success" }] }]) {
    page = { ...pr, ...change };
    await assert.rejects(deliver);
  }
  assert.equal(merges.length, 0);
  run("git", "checkout", "-q", "main");
  await writeFile(join(cwd, "notes.md"), "Unrelated change");
  run("git", "add", "notes.md");
  commit("unrelated");
  run("git", "checkout", "-q", "feature");
  first = page = { ...pr, baseSha: run("git", "rev-parse", "main"), behindBy: 1 };
  await deliver();
  assert.deepEqual({ ...merges[0] }, { repository, number: 4, expectedHeadSha: sha, method: "squash" });
  run("python3", work, ticket, "--release");
  await assert.rejects(deliver, /stale ticket attempt/);
  assert.equal(merges.length, 1);
});
