// In a T3 functions.exec cell, discover projects visible to the chat that will delegate.
// Return only scheduling data. In particular, never forward project scripts or preferences.
async function discoverWorkers(tools, repository, { os, arch, exclude = [] } = {}) {
  if (!repository) throw new Error("Expected the confirmed repository key");
  const inventory = { repository, workers: [] };
  let links;
  try {
    links = await tools.mcp__t3_code__t3_environment_links({});
  } catch {
    return inventory;
  }
  const local = links.structuredContent?.environmentId;
  if (links.isError || !local || !Array.isArray(links.structuredContent.links)) return inventory;
  const candidates = links.structuredContent.links.filter(link =>
    link.environmentId && link.environmentId !== local && !exclude.includes(link.environmentId) &&
    link.status === "reachable" &&
    ["approval-required", "auto-accept-edits", "auto", "full-access"].includes(link.access));

  async function inspect(environmentId) {
    const response = await tools.mcp__t3_code__t3_environment_read({ environmentId });
    const info = response.structuredContent;
    if (response.isError || info?.environmentId !== environmentId ||
        (os && info.platform?.os !== os) || (arch && info.platform?.arch !== arch)) return;
    const machine = info.machine;
    if (!machine || !["cpu", "memory", "io", "disk"].every(key => machine.pressure?.[key] === "none")) return;
    const { cpuCount, cpuUsedPercent, memoryAvailableGb, diskFreeGb } = machine;
    if (!Number.isSafeInteger(cpuCount) || cpuCount < 1 || !Number.isFinite(cpuUsedPercent) ||
        cpuUsedPercent < 0 || cpuUsedPercent > 100 || !Number.isFinite(memoryAvailableGb) ||
        !Number.isFinite(diskFreeGb)) return;
    const freeCpus = cpuCount * (100 - cpuUsedPercent) / 100;
    if (Math.min(freeCpus, memoryAvailableGb, diskFreeGb) < 1) return;

    let cursor = 0;
    const matches = new Set();
    do {
      const page = await tools.mcp__t3_code__t3_project_list({ environmentId, cursor });
      if (page.isError) return;
      for (const project of page.structuredContent.projects) {
        if (!project.deletedAt && !project.archivedAt &&
            project.repositoryIdentity?.canonicalKey === repository) matches.add(project.id);
      }
      const next = page.structuredContent.nextCursor;
      if (next !== null && (!Number.isSafeInteger(next) || next <= cursor)) return;
      cursor = next;
    } while (cursor !== null);
    const [projectId] = matches;
    if (matches.size !== 1 || typeof projectId !== "string" || !projectId.trim()) return;
    return { environmentId, projectId, freeCpus, memoryAvailableGb, diskFreeGb };
  }

  const ids = new Set(candidates.map(link => link.environmentId));
  const results = await Promise.allSettled(Array.from(ids, inspect));
  for (const result of results) {
    if (result.status === "fulfilled" && result.value) inventory.workers.push(result.value);
  }
  return inventory;
}
