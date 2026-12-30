// Run in a T3 functions.exec cell. Contacts come from verified peers.
async function updateAndWake(tools, cmd, contacts, attempt) {
  const result = await tools.exec_command({ cmd });
  const deliveries = [];
  if (result.exit_code !== 0) return { result, deliveries };
  for (const line of result.output.split("\n")) {
    const open = line.startsWith("READY ");
    if (!open && !line.startsWith("WAKE ")) continue;
    const record = { delivery: "relay" };
    deliveries.push(record);
    try {
      const event = JSON.parse(line.slice(open ? 6 : 5));
      const target = !open && event?.task === "repository" && event?.sourceAttempt !== undefined;
      const source = target ? event.sourceAttempt : event?.attempt;
      const valid = value => typeof value === "string" && value.trim().length > 0;
      if (!attempt || source !== attempt || !Number.isSafeInteger(event?.revision) || event.revision < 1 ||
          ![event.attempt, event.task, event.clientRequestId].every(valid) ||
          (open ? event.owner !== undefined || event.sourceAttempt !== undefined : !valid(event.owner))) {
        throw new Error("Invalid or stale follow-up. Recover from --status.");
      }
      record.event = event;
      // The peer making the update can claim or recruit. Never route open work to a guessed contact.
      if (open) {
        record.delivery = "claim";
        continue;
      }
      const contact = contacts.get(event.owner);
      if (!contact?.threadId || !contact.brief) continue;
      if (target ? contact.attempt !== event.attempt : contact.attempt && contact.attempt !== attempt) continue;
      const { threadId, environmentId, brief } = contact;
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
        message: brief + (target ? "\nRepository state changed. Recheck schedule.py status and the live base. "
          : "\nA dependency is ready. Check --status and your current claims, scope and SHA. ") +
          "Resume only if still ready and within budget. Ignore stale or duplicate wakes.",
      });
      if (!sent.isError && sent.structuredContent?.threadId === threadId &&
          ["started", "queued", "steered", "restarted"].includes(sent.structuredContent.delivery)) {
        record.delivery = sent.structuredContent.delivery;
        record.taskId = sent.structuredContent.taskId;
      }
    } catch (error) {
      record.error = error instanceof SyntaxError ? "Malformed follow-up. Recover from --status." : String(error);
    }
  }
  return { result, deliveries };
}
