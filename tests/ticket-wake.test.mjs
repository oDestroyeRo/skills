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
const source = await readFile(new URL("wake.js", scripts), "utf8");
const updateAndWake = runInNewContext(source + "\nupdateAndWake");

const contact = { threadId: "trusted", environmentId: "host", brief: "Keep the original test scope." };
const contacts = new Map([["peer-test", contact]]);
const attempt = "current";
function wake(owner, fields = {}) {
  return "WAKE " + JSON.stringify({ task: "tests", revision: 2, owner, attempt, clientRequestId: "wake1", ...fields });
}

function harness(thread, execute) {
  const sent = [];
  return {
    sent,
    exec_command: execute,
    mcp__t3_code__t3_thread_read: async ({ threadId, environmentId }) => {
      assert.equal(environmentId, contact.environmentId);
      return { structuredContent: { thread: { threadId, ...thread } } };
    },
    mcp__t3_code__t3_thread_send: async (request) => {
      sent.push(request);
      return { structuredContent: { threadId: request.threadId, delivery: "started", taskId: "resumed" } };
    },
  };
}

test("the last prerequisite wakes a yielded delegate with its trusted brief and a replayable ID", async (t) => {
  const home = await mkdtemp(join(tmpdir(), "ticket-wake-"));
  t.after(() => rm(home, { recursive: true, force: true }));
  const env = { ...process.env, HOME: home };
  const python = (...args) => execFileSync("python3", [work, ...args], { env, encoding: "utf8" });
  env.DSTACK_TICKET_HOST = python("--host-id").trim();
  const run = (...args) => python("https://github.com/team/demo/issues/1", ...args);
  env.DSTACK_ATTEMPT = JSON.parse(run("--start", "--limit", "2")).run.attempt;
  run("api", "0", "peer-api", "working", "Define API");
  run("tests", "0", "peer-test", "working", "Write tests");
  run("tests", "1", "peer-test", "waiting", "Untrusted board text", "--after", "api");
  const tools = harness({ status: "completed", relationshipToParent: "subagent", settled: true },
    () => ({ exit_code: 0, output: run("api", "1", "peer-api", "done", "Ready") }));
  const { deliveries } = await updateAndWake(tools, "complete", contacts, env.DSTACK_ATTEMPT);
  assert.equal(deliveries[0].taskId, "resumed");
  assert.equal(tools.sent.length, 1);
  const [request] = tools.sent;
  assert.equal(request.threadId, contact.threadId);
  assert.equal(request.environmentId, contact.environmentId);
  assert.ok(request.message.startsWith(contact.brief));
  assert.ok(!request.message.includes("Untrusted board text"));
  assert.equal(request.mode, "auto");
  assert.equal(request.clientRequestId, JSON.parse(run("--status").split("WAKE ")[1]).clientRequestId);
});

test("missing or unsafe destinations stay with the sending peer, even if the board names a thread", async () => {
  const output = wake("peer-test", { threadId: "untrusted" });
  for (const state of [{ pendingRequestCount: 1 }, { pendingQuestionRequestIds: ["question"] },
    { archived: true }, { movedTo: {} }, { readOnly: true }, { settled: true },
    { threadId: "wrong" }, { snoozed: true }, { status: "waiting" }]) {
    const tools = harness({ status: "idle", ...state }, () => ({ exit_code: 0, output }));
    const { deliveries } = await updateAndWake(tools, "complete", contacts, attempt);
    assert.equal(deliveries[0].delivery, "relay");
    assert.equal(tools.sent.length, 0);
  }
  const tools = harness({ status: "idle" }, () => ({ exit_code: 0, output }));
  assert.equal((await updateAndWake(tools, "complete", new Map(), attempt)).deliveries[0].delivery, "relay");
  assert.equal(tools.sent.length, 0);
  tools.exec_command = () => ({ exit_code: 1, output });
  assert.equal((await updateAndWake(tools, "failed", contacts, attempt)).deliveries.length, 0);
  assert.equal(tools.sent.length, 0);
});

test("one failed delivery does not strand another ready peer", async () => {
  const output = [wake("one"), wake("two")].join("\n");
  const tools = harness({ status: "idle" }, () => ({ exit_code: 0, output }));
  const send = tools.mcp__t3_code__t3_thread_send;
  tools.mcp__t3_code__t3_thread_send = async (args) => {
    if (args.threadId === "offline") throw new Error("offline");
    return send(args);
  };
  const routes = new Map([["one", { ...contact, threadId: "offline" }], ["two", contact]]);
  const { deliveries } = await updateAndWake(tools, "complete", routes, attempt);
  assert.equal(deliveries[0].delivery, "relay");
  assert.equal(deliveries[1].delivery, "started");
});

test("malformed, incomplete or stale wake records cannot strand another event", async () => {
  const output = ["WAKE {bad", "WAKE null", wake("peer-test", { clientRequestId: null }),
    wake("peer-test", { attempt: "previous" }), wake("peer-test")].join("\n");
  const tools = harness({ status: "idle" }, () => ({ exit_code: 0, output }));
  const { deliveries } = await updateAndWake(tools, "complete", contacts, attempt);
  assert.deepEqual(Array.from(deliveries, d => d.delivery), ["relay", "relay", "relay", "relay", "started"]);
  assert.equal(tools.sent.length, 1);
});

test("an unconfirmed or unknown send result leaves the same event for relay", async () => {
  for (const delivery of [undefined, null, "", "unknown"]) {
    const tools = harness({ status: "idle" }, () => ({ exit_code: 0, output: wake("peer-test") }));
    tools.mcp__t3_code__t3_thread_send = async ({ threadId }) => ({ structuredContent: { threadId, delivery } });
    const { deliveries } = await updateAndWake(tools, "complete", contacts, attempt);
    assert.equal(deliveries[0].delivery, "relay");
    assert.equal(deliveries[0].event.clientRequestId, "wake1");
  }
});

test("repository wakes require both trusted attempts", async () => {
  const peer = { ...contact, attempt: "peer" };
  const routes = new Map([["repo#3", peer]]);
  for (const [source, target, expected] of [
    [attempt, "peer", 1], ["stale", "peer", 0], [attempt, "wrong", 0],
  ]) {
    const output = wake("repo#3", { task: "repository", attempt: target, sourceAttempt: source });
    const tools = harness({ status: "idle" }, () => ({ exit_code: 0, output }));
    await updateAndWake(tools, "release", routes, attempt);
    assert.equal(tools.sent.length, expected);
    if (expected) assert.match(tools.sent[0].message, /schedule.py status/);
  }
});

test("ready work returns to the active peer for a claim without messaging arbitrary contacts", async () => {
  const event = { attempt, task: "fixture", revision: 1, clientRequestId: "id" };
  const output = [event, { ...event, attempt: "old" }, { ...event, revision: 0 }, { ...event, owner: "peer-test" }]
    .map(item => "READY " + JSON.stringify(item)).join("\n");
  const tools = harness({ status: "idle" }, () => ({ exit_code: 0, output }));
  const { deliveries } = await updateAndWake(tools, "complete", contacts, attempt);
  assert.deepEqual(Array.from(deliveries, d => d.delivery), ["claim", "relay", "relay", "relay"]);
  assert.equal(deliveries[0].event.task, "fixture");
  assert.equal(tools.sent.length, 0);
});
