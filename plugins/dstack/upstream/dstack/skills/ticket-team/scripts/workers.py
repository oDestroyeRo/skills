"""Place new T3 peers under the ticket lock, then the shared host capacity lock."""

from collections import Counter
import hashlib
import json
import math

from ticket import directory_lock, read_json, write_atomic


def choose(inventory, run, assignments, previous=None):
    if (not isinstance(inventory, dict) or inventory.get("repository") != run["issue"].rsplit("#", 1)[0]
            or not isinstance(inventory.get("workers"), list)):
        raise ValueError("Expected an inventory for this ticket repository")
    occupied = Counter(entry["target"]["environmentId"] for peers in assignments.values()
                       for entry in peers.values() if entry["reserved"] and entry["target"])
    seen = set()
    choices = []
    for worker in inventory["workers"]:
        if not isinstance(worker, dict):
            raise ValueError("Invalid worker")
        env, project = worker.get("environmentId"), worker.get("projectId")
        if not all(isinstance(key, str) and key.strip() for key in (env, project)) or env in seen:
            raise ValueError("Expected distinct linked environments and matching project IDs")
        seen.add(env)
        free = [worker.get(key) for key in ("freeCpus", "memoryAvailableGb", "diskFreeGb")]
        if not all(type(value) in (float, int) and math.isfinite(value) and value >= 1 for value in free):
            raise ValueError("Expected available CPU, memory and disk for each worker")
        # Spread simultaneous launches before reusing a machine. Count reservations
        # even if a new child hasn't started consuming resources yet.
        if previous and previous != dict(environmentId=env, projectId=project):
            continue
        if occupied[env] < int(min(free)):
            cores, memory, disk = free
            choices.append((occupied[env], -cores, -memory, -disk, env, project))
    if not choices:
        if previous:
            raise ValueError("Previous worker unavailable. Hand off the claim before recruiting another peer.")
        return None
    *_, env, project = min(choices)
    return dict(environmentId=env, projectId=project)


def reconcile(directory, run, rows, *, launch=None, release=False):
    """Keep destinations for the attempt. Only live claims hold reservations."""
    pool = directory.parent / "capacity"
    path = pool / "workers.json"
    if launch is None and not path.exists():
        return
    with directory_lock(pool):
        assignments = read_json(path) or {}
        attempt = run["attempt"]
        previous = assignments.get(attempt, {})
        live = {row.owner for row in rows.values() if row.state in ("working", "waiting")}
        # A wake resumes on the same machine. Keep its slot until the last live
        # claim ends. A later claim by an idle peer needs fresh admission.
        peers = {}
        if not release:
            for owner, entry in previous.items():
                if owner in live:
                    peers[owner] = entry
                elif entry["target"]:
                    peers[owner] = dict(entry, reserved=False)
        if launch:
            task, owner, revision, inventory = launch
            replay = owner in peers and peers[owner]["reserved"]
            reuse = owner in peers and not replay
            if not replay:
                identity = json.dumps([attempt, task, owner, revision]).encode()
                bound = peers[owner]["target"] if reuse else None
                target = choose(inventory, run, {**assignments, attempt: peers}, bound)
                peers[owner] = dict(target=target, reserved=True,
                                    clientRequestId="dstack-peer-" + hashlib.sha256(identity).hexdigest())
        if previous != peers:
            if peers:
                assignments[attempt] = peers
            else:
                assignments.pop(attempt)
            write_atomic(path, json.dumps(assignments) + "\n")
        if launch:
            return dict(peers[owner], replay=replay, reuse=reuse)
