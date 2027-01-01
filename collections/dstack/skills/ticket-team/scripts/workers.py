"""Record placements under the caller's ticket lock. Other tickets supply load hints only."""

from collections import Counter
import hashlib
import json
import math
import re

from ticket import read_json, write_atomic


def reservations(peers):
    return Counter(entry["target"]["environmentId"] for entry in peers.values()
                   if entry["reserved"] and entry["target"])


def worker_load(directory, peers):
    occupied = reservations(peers)
    # Each writer replaces its own file atomically. Never take another ticket's lock
    # or let an unavailable snapshot prevent a launch.
    for other in directory.parent.iterdir():
        if other == directory or not re.fullmatch("[0-9a-f]{64}", other.name):
            continue
        path = other / "WORKERS.json"
        try:
            if other.is_symlink() or not path.is_file():
                continue
            record = read_json(path)
            if record:
                occupied.update(reservations(record["peers"]))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    return occupied


def choose(inventory, run, directory, peers, previous=None):
    if (not isinstance(inventory, dict) or inventory.get("repository") != run["issue"].rsplit("#", 1)[0]
            or not isinstance(inventory.get("workers"), list)):
        raise ValueError("Expected an inventory for this ticket repository")
    workers = inventory["workers"]
    occupied = worker_load(directory, peers) if len(workers) > 1 and not previous else Counter()
    seen = set()
    choices = []
    for worker in workers:
        if not isinstance(worker, dict):
            raise ValueError("Invalid worker")
        env, project = worker.get("environmentId"), worker.get("projectId")
        if not all(isinstance(key, str) and key.strip() for key in (env, project)) or env in seen:
            raise ValueError("Expected distinct linked environments and matching project IDs")
        seen.add(env)
        free = [worker.get(key) for key in ("freeCpus", "memoryAvailableGb", "diskFreeGb")]
        if not all(type(value) in (float, int) and math.isfinite(value) and value >= 1 for value in free):
            raise ValueError("Expected available CPU, memory and disk for each worker")
        if previous and previous != dict(environmentId=env, projectId=project):
            continue
        # Balance concurrent launches across healthy machines without capping workers.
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
    path = directory / "WORKERS.json"
    record = read_json(path)
    if launch is None and record is None:
        return
    attempt = run["attempt"]
    if record is not None and record.get("attempt") != attempt:
        raise ValueError("Worker assignments belong to a different attempt")
    previous = record.get("peers") if record is not None else {}
    if not isinstance(previous, dict):
        raise ValueError("Invalid ticket worker assignments")
    live = {row.owner for row in rows.values() if row.state in ("working", "waiting")}
    # Waiting peers resume on the same machine and still count for balancing.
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
            target = choose(inventory, run, directory, peers, bound)
            peers[owner] = dict(target=target, reserved=True,
                                clientRequestId="dstack-peer-" + hashlib.sha256(identity).hexdigest())
    if previous != peers:
        if peers:
            write_atomic(path, json.dumps(dict(attempt=attempt, peers=peers)) + "\n")
        else:
            path.unlink()
    if launch:
        return dict(peers[owner], replay=replay, reuse=reuse)
