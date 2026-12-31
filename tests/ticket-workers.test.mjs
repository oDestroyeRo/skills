import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { runInNewContext } from "node:vm";

const scripts = new URL("../collections/dstack/skills/ticket-team/scripts/", import.meta.url);
const work = fileURLToPath(new URL("work.py", scripts));
const source = await readFile(new URL("workers.js", scripts), "utf8");
const discoverWorkers = runInNewContext(source + "\ndiscoverWorkers");
const repository = "gitlab.example/team/sub/demo";
const pressure = { cpu: "none", memory: "none", io: "none", disk: "none" };
const machine = { cpuCount: 8, cpuUsedPercent: 25, memoryAvailableGb: 5, diskFreeGb: 12, pressure };
const project = { id: "demo", repositoryIdentity: { canonicalKey: repository }, scripts: ["private"] };
const link = (environmentId, changes) => ({ environmentId, status: "reachable", access: "auto", ...changes });

function harness(links) {
  return {
    mcp__t3_code__t3_environment_links: () => ({ structuredContent: { environmentId: "local", links } }),
    mcp__t3_code__t3_environment_read: ({ environmentId }) => ({
      structuredContent: { environmentId, platform: { os: "linux", arch: "x64" }, machine },
    }),
    mcp__t3_code__t3_project_list: () => ({ structuredContent: { projects: [project], nextCursor: null } }),
  };
}

test("discovery supplies the claimed peer's T3 target without forwarding private data", async t => {
  const home = await mkdtemp(join(tmpdir(), "t3-workers-"));
  t.after(() => rm(home, { recursive: true, force: true }));
  const env = { ...process.env, HOME: home };
  const python = (args, input) => execFileSync("python3", [work, ...args], { env, encoding: "utf8", input });
  env.DSTACK_TICKET_HOST = python(["--host-id"]).trim();
  const ticket = "https://gitlab.example/Team/Sub/Demo/-/issues/4";
  const { run } = JSON.parse(python([ticket, "--start", "--limit", "2"]));
  env.DSTACK_ATTEMPT = run.attempt;
  python([ticket, "tests", "0", "p2", "working", "private note"]);
  const tools = harness([link("linux"), link("offline"), link("slow")]);
  const read = tools.mcp__t3_code__t3_environment_read;
  tools.mcp__t3_code__t3_environment_read = request => {
    if (request.environmentId === "offline") throw new Error("link dropped");
    const result = read(request);
    if (request.environmentId === "slow") result.structuredContent.machine = { ...machine, cpuUsedPercent: 75 };
    return result;
  };
  const inventory = await discoverWorkers(tools, repository);
  assert.equal(inventory.workers.length, 2);
  assert.equal(inventory.workers[0].freeCpus, 6);
  assert.ok(!JSON.stringify(inventory).includes("private"));
  const response = python([ticket, "--brief", "tests", "p2", "1", "--place"], JSON.stringify(inventory));
  const route = JSON.parse(response);
  assert.deepEqual(route.target, { environmentId: "linux", projectId: "demo" });
  assert.equal(route.replay, false);
  assert.ok(route.brief.includes(run.attempt));
  assert.ok(!response.includes("private note"));
});

test("only authorized, reachable links with the requested platform can supply a project", async () => {
  const tools = harness([link("local"), link("excluded"), link("expired", { status: "expired" }),
    link("offline", { status: "unreachable" }), link("readonly", { access: "read-only" }),
    link("unknown", { access: null }), link("ok"), link("ok")]);
  const reads = [];
  const read = tools.mcp__t3_code__t3_environment_read;
  tools.mcp__t3_code__t3_environment_read = request => {
    reads.push(request.environmentId);
    return read(request);
  };
  const options = { exclude: ["excluded"], os: "linux", arch: "x64" };
  assert.equal((await discoverWorkers(tools, repository, options)).workers.length, 1);
  assert.deepEqual(reads, ["ok"]);
  for (const constraints of [{ os: "darwin" }, { arch: "arm64" }]) {
    assert.equal((await discoverWorkers(tools, repository, constraints)).workers.length, 0);
  }
});

test("unavailable discovery keeps the remote inventory empty", async () => {
  for (const tools of [{}, harness([]), { mcp__t3_code__t3_environment_links: () => ({ isError: true }) }]) {
    const inventory = await discoverWorkers(tools, repository);
    assert.equal(inventory.repository, repository);
    assert.equal(inventory.workers.length, 0);
  }
});

test("missing or busy machines are skipped before reading projects", async () => {
  const tools = harness([link("other")]);
  let reads = 0;
  tools.mcp__t3_code__t3_project_list = () => { reads++; };
  for (const change of [{ machine: null }, { environmentId: "different" },
    ...[{ pressure: null }, { pressure: { ...pressure, io: "severe" } },
      { pressure: { ...pressure, memory: "elevated" } }, { cpuUsedPercent: null }, { cpuUsedPercent: 99 },
      { cpuUsedPercent: -1 }, { diskFreeGb: null }, { memoryAvailableGb: "NaN" }, { memoryAvailableGb: 0.9 }]
      .map(fields => ({ machine: { ...machine, ...fields } }))]) {
    tools.mcp__t3_code__t3_environment_read = () => ({
      structuredContent: { environmentId: "other", machine, ...change },
    });
    assert.equal((await discoverWorkers(tools, repository)).workers.length, 0);
  }
  assert.equal(reads, 0);
});

test("all pages must identify exactly one active project for the full repository", async () => {
  const tools = harness([link("ok"), link("ambiguous"), link("stale"), link("missing"), link("error")]);
  tools.mcp__t3_code__t3_project_list = ({ environmentId, cursor }) => {
    if (environmentId === "error") return { isError: true };
    if (cursor === 0) {
      const projects = [{ ...project, id: "old", archivedAt: "yesterday" },
        { ...project, id: "gone", deletedAt: "today" },
        { id: "wrong", title: "demo", repositoryIdentity: { canonicalKey: "gitlab.example/other/demo" } }];
      if (environmentId === "ambiguous") projects.push({ ...project, id: "second" });
      return { structuredContent: { projects, nextCursor: 3 } };
    }
    return { structuredContent: {
      projects: environmentId === "missing" ? [] : [project], nextCursor: environmentId === "stale" ? 3 : null,
    } };
  };
  const { workers } = await discoverWorkers(tools, repository);
  assert.deepEqual(Array.from(workers, w => w.environmentId), ["ok"]);
});
