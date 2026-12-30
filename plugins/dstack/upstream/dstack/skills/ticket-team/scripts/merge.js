// Run in a T3 functions.exec cell on the ticket host. Defaults to a read-only preflight.
async function mergeVerified(tools, { verify, ticket, host, attempt, repository, number, sha, method, merge }) {
  const read = async (cursor) => {
    const request = { repository, number, ...(cursor ? { cursor } : { include: ["checks"] }) };
    const response = await tools.mcp__t3_code__pull_request_read(request);
    const pr = response.structuredContent;
    if (response.isError || !pr || pr.headSha !== sha || pr.repository !== repository || pr.number !== number) {
      throw new Error("Cannot confirm the current PR/MR and head");
    }
    return pr;
  };
  let pr = await read();
  // This T3 cursor replaces the first list with *all* runs, including successes.
  if (pr.passedAndSkippedRunsCursor) {
    const full = await read(pr.passedAndSkippedRunsCursor);
    if (full.url !== pr.url || full.baseBranch !== pr.baseBranch || full.headBranch !== pr.headBranch) {
      throw new Error("PR/MR target changed while reading checks");
    }
    pr = full;
  }
  const quote = value => "'" + String(value).replaceAll("'", "'\\''") + "'";
  const args = ["env", "DSTACK_TICKET_HOST=" + host, "DSTACK_ATTEMPT=" + attempt,
    "python3", verify, ticket, "gate", sha, "--number", number];
  if (merge === true) args.push("--authorize");
  const cmd = "printf %s " + quote(JSON.stringify(pr)) + " | " + args.map(quote).join(" ");
  const result = await tools.exec_command({ cmd, yield_time_ms: 30000 });
  if (result.exit_code !== 0) throw new Error(result.output || "Verification did not finish");
  const target = JSON.parse(result.output);
  if (target.repository !== repository || target.number !== number || target.expectedHeadSha !== sha) {
    throw new Error("Unexpected merge target");
  }
  if (merge !== true) return target;
  return tools.mcp__t3_code__pull_request_merge({ ...target, method });
}
