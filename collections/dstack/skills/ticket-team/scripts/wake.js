// Run in a T3 functions.exec cell. Contacts come from verified ticket delegates.
async function updateAndWake(tools, cmd, contacts) {
  const result = await tools.exec_command({ cmd });
  const deliveries = [];
  if (result.exit_code !== 0) return { result, deliveries };
  for (const line of result.output.split("\n")) {
    if (!line.startsWith("WAKE {")) continue;
    const event = JSON.parse(line.slice(5));
    const contact = contacts.get(event.owner);
    const record = { event, delivery: "relay" };
    deliveries.push(record);
    if (!contact?.threadId || !contact.brief) continue;
    const { threadId, environmentId, brief } = contact;
    try {
      const info = await tools.mcp__t3_code__t3_thread_read({
        threadId, environmentId, limit: 1, maxCharsPerItem: 1,
      });
      const thread = info.structuredContent?.thread;
      // T3 settles a delegate when it yields by ending its turn.
      const yielded = thread?.status === "completed" &&
        (thread.relationshipToParent === "subagent" || thread.delegatedFrom);
      if (info.isError || thread?.threadId !== threadId || thread.readOnly ||
          thread.archived || thread.snoozed || (thread.settled && !yielded) ||
          thread.movedTo || thread.pendingRequestCount ||
          thread.pendingQuestionRequestIds?.length || !["idle", "completed", "running"].includes(thread.status)) continue;

      const sent = await tools.mcp__t3_code__t3_thread_send({
        threadId, environmentId, mode: "auto", clientRequestId: event.clientRequestId,
        message: brief + "\nA dependency is ready. Check --status and your current claims, scope and SHA. " +
          "Resume only if still ready and within budget. Ignore stale or duplicate wakes.",
      });
      if (!sent.isError && sent.structuredContent?.threadId === threadId) {
        record.delivery = sent.structuredContent.delivery;
        record.taskId = sent.structuredContent.taskId;
      }
    } catch (error) {
      record.error = String(error);
    }
  }
  return { result, deliveries };
}
