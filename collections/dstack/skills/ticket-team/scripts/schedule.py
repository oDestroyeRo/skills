"""Coordinate final verification and common CI failures across issues on one target."""

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
import re
import sys

sys.dont_write_bytecode = True
from ticket import locked, read_json, write_atomic


@contextmanager
def target(directory, run, base):
    """Always acquire the issue lock before the shared lock. Never lock a peer."""
    if not base or base.startswith("-") or any(c.isspace() for c in base):
        raise ValueError("Expected a target branch")
    repo = run["issue"].rsplit("#", 1)[0]
    key = hashlib.sha256(f"{repo}#{base}".encode()).hexdigest()
    root = directory.parent / "targets"
    root.mkdir(mode=0o700, exist_ok=True)
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        path = root / (key + ".json")
        data = read_json(path) or dict(repo=repo, base=base, queue=[], failures={}, pending={}, revision=0)
        if data["repo"] != repo or data["base"] != base:
            raise ValueError("Unexpected repository queue")
        previous = json.dumps(data)
        yield data
        if previous != json.dumps(data):
            data["revision"] += 1
            write_atomic(path, json.dumps(data, indent=2) + "\n")
    finally:
        os.close(fd)


def member(run):
    return {k: run[k] for k in ("issue", "attempt", "owner")}


def require_turn(directory, run, base):
    with target(directory, run, base) as data:
        if data["queue"][:1] != [member(run)]:
            raise ValueError("Wait for this ticket's final verification turn on " + base)


def require_departed(directory, run):
    # Release runs under the issue lock. No other caller can enroll this attempt now.
    for path in (directory.parent / "targets").glob("*.json"):
        data = read_json(path)
        if member(run) in data["queue"] or any(member(run) in group for group in data["failures"].values()):
            raise ValueError("Leave the repository queue and hand off CI claims on " + data["base"])


def schedule(directory, run, base, action, key=None, head=None):
    me = member(run)
    with target(directory, run, base) as data:
        queue, failures = data["queue"], data["failures"]
        before = queue[:1]
        recipients = []
        pending = data["pending"]
        if action != "status":
            pending.pop(me["attempt"], None)
        if action == "yield":
            if me in queue:
                queue.remove(me)
        elif action == "join":
            if any(me in group[1:] for group in failures.values()):
                raise ValueError("Wait for the shared CI owner before joining")
            if me not in queue:
                queue.append(me)
        elif action == "leave":
            if me in queue:
                queue.remove(me)
            for name, group in list(failures.items()):
                if me in group:
                    first = group[0]
                    group.remove(me)
                    if not group:
                        del failures[name]
                    elif first == me:
                        recipients.append(group[0])
        elif action == "claim":
            group = failures.setdefault(key, [])
            if me not in group:
                group.append(me)
            if group[0] != me and me in queue:
                queue.remove(me)
        elif action == "resolve":
            if failures.get(key, [])[:1] != [me]:
                raise ValueError("Only the current CI owner can resolve this failure")
            recipients.extend(failures.pop(key)[1:])
        elif action in ("advance", "merged"):
            if data.get("head") != head:
                data["head"] = head
                recipients.extend(peer for peer in queue if peer != me)
            if action == "merged" and me in queue:
                queue.remove(me)
        if before != queue[:1] and queue and queue[0] != me:
            recipients.append(queue[0])
        # Keep the latest notification until its destination re-enters the
        # schedule. Status replays missed deliveries even after a blocker is gone.
        outgoing = {}
        for peer in recipients:
            if peer == me:
                continue
            revision = data["revision"] + 1
            identity = json.dumps([data["repo"], base, revision, peer["attempt"]])
            outgoing[peer["attempt"]] = dict(task="repository", owner=peer["issue"], attempt=peer["attempt"],
                                             revision=revision, clientRequestId="dstack-" +
                                             hashlib.sha256(identity.encode()).hexdigest())
        pending.update(outgoing)
        if action == "status":
            outgoing = pending
        position = queue.index(me) + 1 if me in queue else None
        view = dict(base=base, position=position, ready=position == 1, queue=queue,
                    failures=failures, head=data.get("head"))
    print(json.dumps(view))
    for attempt, event in outgoing.items():
        if attempt != run["attempt"]:
            print("WAKE", json.dumps(dict(event, sourceAttempt=run["attempt"])))
    return view


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("ticket")
    parser.add_argument("action", choices=["join", "status", "yield", "leave", "claim", "resolve", "advance"])
    parser.add_argument("--base", required=True)
    parser.add_argument("--key", help="Shared failure identity, e.g. job plus dependency and advisory")
    parser.add_argument("--head", help="Independently confirmed new target SHA")
    args = parser.parse_args()
    if (args.action in ("claim", "resolve")) != bool(args.key and args.key.strip()):
        parser.error("Supply --key only for claim and resolve")
    if args.action == "advance":
        if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", args.head or ""):
            parser.error("Supply the full confirmed target SHA")
    elif args.head is not None:
        parser.error("Supply --head only for advance")
    try:
        with locked(args.ticket) as (directory, run):
            schedule(directory, run, args.base, args.action, args.key, args.head)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"schedule.py: {error}\n")


if __name__ == "__main__":
    main()
