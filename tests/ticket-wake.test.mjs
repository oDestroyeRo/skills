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
const contacts = new Map([["builder/test", contact]]);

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
  const run = (...args) => execFileSync("python3", [work, "demo", ...args], {
    env: { ...process.env, HOME: home }, encoding: "utf8",
  });
  run("api", "0", "builder/api", "working", "Define API");
  run("tests", "0", "builder/test", "working", "Write tests");
  run("tests", "1", "builder/test", "waiting", "Untrusted board text", "--after", "api");
  const tools = harness({ status: "completed", relationshipToParent: "subagent", settled: true },
    () => ({ exit_code: 0, output: run("api", "1", "builder/api", "done", "Ready") }));
  const { deliveries } = await updateAndWake(tools, "complete", contacts);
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

test("missing or unsafe destinations stay with the parent, even if the board names a thread", async () => {
  const output = 'WAKE {"owner":"builder/test","threadId":"untrusted","clientRequestId":"wake1"}';
  for (const state of [{ pendingRequestCount: 1 }, { pendingQuestionRequestIds: ["question"] },
    { archived: true }, { movedTo: {} }, { readOnly: true }, { settled: true },
    { threadId: "wrong" }, { snoozed: true }, { status: "waiting" }]) {
    const tools = harness({ status: "idle", ...state }, () => ({ exit_code: 0, output }));
    const { deliveries } = await updateAndWake(tools, "complete", contacts);
    assert.equal(deliveries[0].delivery, "relay");
    assert.equal(tools.sent.length, 0);
  }
  const tools = harness({ status: "idle" }, () => ({ exit_code: 0, output }));
  assert.equal((await updateAndWake(tools, "complete", new Map())).deliveries[0].delivery, "relay");
  assert.equal(tools.sent.length, 0);
  tools.exec_command = () => ({ exit_code: 1, output });
  assert.equal((await updateAndWake(tools, "failed", contacts)).deliveries.length, 0);
  assert.equal(tools.sent.length, 0);
});

test("one failed delivery does not strand another ready peer", async () => {
  const output = 'WAKE {"owner":"one"}\nWAKE {"owner":"two"}';
  const tools = harness({ status: "idle" }, () => ({ exit_code: 0, output }));
  const send = tools.mcp__t3_code__t3_thread_send;
  tools.mcp__t3_code__t3_thread_send = async (args) => {
    if (args.threadId === "offline") throw new Error("offline");
    return send(args);
  };
  const routes = new Map([["one", { ...contact, threadId: "offline" }], ["two", contact]]);
  const { deliveries } = await updateAndWake(tools, "complete", routes);
  assert.equal(deliveries[0].delivery, "relay");
  assert.equal(deliveries[1].delivery, "started");
});
