"""Coordinate ticket tasks and shared notes without losing concurrent changes."""

import argparse
import hashlib
import json
from pathlib import Path
import sys
from typing import NamedTuple
import uuid

sys.dont_write_bytecode = True  # Installed skills must stay immutable.
from ticket import RUN_VERSION, history_entry, host_id, issue_key, locked, write_atomic
import workers


LEGACY = (
    "# Ticket work\n\n"
    "| Task | Revision | Owner | State | Scope, dependency or handoff |\n"
    "| --- | --- | --- | --- | --- |\n"
)
WORK = (
    "# Ticket work\n\n"
    "| Task | Revision | Owner | State | Scope, dependency or handoff | After |\n"
    "| --- | --- | --- | --- | --- | --- |\n"
)
NOTES = (
    "# Shared notes\n\n"
    "| ID | Revision | Editor | Kind | Text |\n"
    "| --- | --- | --- | --- | --- |\n"
)
STATES = ("working", "waiting", "open", "done")


class Task(NamedTuple):
    revision: int
    owner: str
    state: str
    note: str
    after: str = ""


class Note(NamedTuple):
    revision: int
    editor: str
    kind: str
    text: str


def identifier(value):
    if not value or value == "-" or "|" in value or any(c.isspace() for c in value):
        raise ValueError("Use single identifiers without spaces or pipes")
    return value


def message(value):
    text = " ".join(value.split()).replace("|", "&#124;")
    if not text:
        raise ValueError("Provide a nonempty note")
    return text


def read_rows(path, header):
    if path.is_symlink():
        raise ValueError(f"Refusing to follow a {path.name} symlink")
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8")
    if header == WORK and text.startswith(LEGACY):
        header = LEGACY
    if not text.startswith(header):
        raise ValueError(f"Unrecognized {path.name} format, preserving existing file")
    rows = {}
    for line in text[len(header):].splitlines():
        if not line.startswith("| ") or not line.endswith(" |"):
            raise ValueError(f"Malformed {path.name} row")
        fields = line[2:-2].split(" | ")
        if len(fields) != (6 if header == WORK else 5):
            raise ValueError(f"Wrong column count in {path.name}")
        key, rev, *values = fields
        if identifier(key) in rows or not rev.isdecimal() or int(rev) < 1:
            raise ValueError(f"Invalid or duplicate row for {key}")
        if header == NOTES:
            rows[key] = Note(int(rev), *values)
        else:
            row = Task(int(rev), *values)
            if row.state not in STATES or (row.state == "open") != (row.owner == "-"):
                raise ValueError(f"Invalid state or owner for {key}")
            rows[key] = row
    return rows


def format_row(key, row):
    return "| " + " | ".join((key, *map(str, row))) + " |"


def write_rows(path, header, rows):
    write_atomic(path, header + "".join(format_row(key, row) + "\n" for key, row in rows.items()))


def shared_notes(path, args):
    rows = read_rows(path, NOTES)
    if args.search is not None:
        for key, row in rows.items():
            if row.kind == "-" or (args.kind and row.kind != args.kind):
                continue
            if args.search.casefold() in f"{key} {row.kind} {row.text}".casefold():
                print(format_row(key, row))
        return

    if args.post:
        key, editor, kind, text = args.post
        if identifier(key) in rows:
            raise ValueError(f"Note ID {key} already used. Choose another ID or edit the note.")
        row = Note(1, identifier(editor), identifier(kind), message(text))
    else:
        key, rev, editor, *text = args.edit or args.delete
        old = rows.get(key)
        if not old or old.kind == "-" or old.revision != int(rev):
            raise ValueError(f"Note {key} is missing, deleted or changed. Search again.")
        # Keep the ID reserved so an old edit cannot apply to a new note.
        row = Note(old.revision + 1, identifier(editor), old.kind if text else "-",
                   message(text[0]) if text else "-")
    rows[key] = row
    write_rows(path, NOTES, rows)
    print(format_row(key, row))


def check_dependencies(rows, task, after):
    pending = list(after)
    seen = set()
    while pending:
        key = pending.pop()
        if key == task:
            raise ValueError(f"Dependency cycle involving {task}")
        if key not in rows:
            raise ValueError(f"Unknown prerequisite {key}")
        if key not in seen:
            seen.add(key)
            pending.extend(rows[key].after.split())


def outstanding(rows, row):
    return [key for key in row.after.split() if rows[key].state != "done"]


def ready(rows, run):
    """Return unclaimed follow-ups and resumable claims under the ticket limit."""
    events = {}
    active = working_owners(rows)
    for key, row in rows.items():
        if row.state != "open" and not (row.state == "waiting" and row.after):
            continue
        if outstanding(rows, row) or (len(active) >= run["limit"] and row.owner not in active):
            continue
        # A reopened prerequisite creates a new wake even if the waiter has not run.
        inputs = [(dep, rows[dep].revision) for dep in row.after.split()]
        identity = json.dumps([run["attempt"], key, row.owner, row.revision, inputs]).encode()
        events[key] = dict(task=key, revision=row.revision, attempt=run["attempt"],
                           clientRequestId="dstack-" + hashlib.sha256(identity).hexdigest())
        if row.state == "waiting":
            events[key]["owner"] = row.owner
    return events


def working_owners(rows):
    return {row.owner for row in rows.values() if row.state == "working"}


def queue_task(rows, key, text, after=()):
    if identifier(key) in rows:
        raise ValueError(f"Task {key} already exists. Reread WORK.md.")
    check_dependencies(rows, key, after)
    rows[key] = Task(1, "-", "open", message(text), " ".join(dict.fromkeys(after)))


def queue_resolution(path, run, sha, revision):
    """Queue both follow-ups under the submission lock without sharing findings."""
    rows = read_rows(path, WORK)
    before = ready(rows, run)
    task = "resolve-" + revision
    queue_task(rows, task, f"Resolve open findings for {sha} in review {revision}")
    queue_task(rows, "recheck-" + revision, "Verify the resulting candidate independently", [task])
    write_rows(path, WORK, rows)
    notify(rows, run, before)


def change_task(rows, args):
    if args.queue:
        key, text = args.queue
        queue_task(rows, key, text, args.after)
        return f"{key} revision 1 (-, open)"

    key, rev, owner, state, text = args.change
    identifier(key)
    identifier(owner)
    old = rows.get(key, Task(0, "-", "open", ""))
    if int(rev) != old.revision:
        raise ValueError(f"{key} is at revision {old.revision} ({old.owner}, {old.state}). Reread WORK.md.")
    if state not in STATES or (args.after and state != "waiting"):
        raise ValueError("Use working, waiting [--after TASK ...], open or done")
    if old.state == "open":
        if state != "working":
            raise ValueError("Claim an open or new task as working first")
    elif old.state == "done":
        if state != "open":
            raise ValueError("Reopen a completed task before claiming it again")
    elif old.owner != owner:
        raise ValueError(f"{key} belongs to {old.owner}. Coordinate a handoff first.")

    after = ""
    if state == "waiting":
        check_dependencies(rows, key, args.after)
        after = " ".join(dict.fromkeys(args.after)) or old.after
    elif state == "open":
        owner, after = "-", old.after
    elif pending := outstanding(rows, old):
        if old.state != "open":
            raise ValueError(f"{key} still needs {' '.join(pending)}")
        # Taking over a released task also takes over its outstanding dependencies.
        state, after = "waiting", old.after
    if state == "working":
        active = working_owners(rows)
        if owner not in active and len(active) >= args.limit:
            raise ValueError("Working owner limit reached. Reuse an active owner or wait.")
    row = Task(old.revision + 1, owner, state, message(text), after)
    rows[key] = row
    return f"{key} revision {row.revision} ({owner}, {state})"


def retire(rows, args):
    owner, *claims = args.retire
    identifier(owner)
    active = {key: row for key, row in rows.items()
              if row.owner == owner and row.state in ("working", "waiting")}
    if sorted(claims) != sorted(f"{key}={row.revision}" for key, row in active.items()):
        raise ValueError(f"Claims changed. Confirm every active TASK=REV for {owner} in WORK.md.")
    for key, row in active.items():
        rows[key] = Task(row.revision + 1, "-", "open", f"From {owner}. {row.note}", row.after)
    return f"Released {len(active)} task(s) for {owner}"


def notify(rows, run, before):
    for key, event in ready(rows, run).items():
        if before.get(key) != event:
            print("WAKE" if "owner" in event else "READY", json.dumps(event))


def tasks(path, args, run):
    rows = read_rows(path, WORK)
    if args.status:
        # Recover a reservation left behind if a prior update stopped after writing WORK.md.
        workers.reconcile(path.parent, run, rows)
        active = sorted(working_owners(rows))
        print(f"Working owners ({len(active)})", *active)
        for key, row in rows.items():
            if row.state != "done":
                pending = " ".join(outstanding(rows, row))
                print(format_row(key, row._replace(note="-" if args.blind else row.note, after=pending)))
        before = {}
    else:
        args.limit = min(run["limit"], args.limit or run["limit"])
        before = ready(rows, run)
        result = retire(rows, args) if args.retire else change_task(rows, args)
        write_rows(path, WORK, rows)
        workers.reconcile(path.parent, run, rows)
        print(result)
    notify(rows, run, before)


def attempt(directory, args, run):
    path = directory / "RUN.json"
    if args.start:
        if run:
            raise ValueError("Ticket already started. Use --inspect to confirm the existing attempt.")
        run = dict(version=RUN_VERSION, issue=issue_key(args.ticket), host=host_id(),
                   attempt=uuid.uuid4().hex, limit=args.limit)
        write_atomic(path, json.dumps(run) + "\n")
    elif args.release:
        board = directory / "WORK.md"
        if any(row.state != "done" for row in read_rows(board, WORK).values()):
            raise ValueError("Resolve all outstanding tasks before releasing the ticket")
        workers.reconcile(directory, run, {}, release=True)
        # Completed tasks must not satisfy dependencies in a later attempt.
        dest = history_entry(directory)
        if board.exists():
            board.rename(dest / board.name)
        path.rename(dest / path.name)
        run = None
    print(json.dumps(dict(directory=str(directory), run=run)))


def brief(directory, args, run):
    task, owner, revision = args.brief
    rows = read_rows(directory / "WORK.md", WORK)
    row = rows.get(task)
    if not row or (row.owner, row.revision, row.state) != (owner, int(revision), "working"):
        raise ValueError("Expected task, owner and current working revision")
    scripts = Path(__file__).resolve().parent
    text = (f"Ticket {args.ticket} on {run['host']}, attempt {run['attempt']}. "
            f"Task {task} revision {revision}, owner {owner}. "
            f"Board {directory}. Scripts {scripts}.\n" +
            (scripts.parent / "references" / "assignment.md").read_text().strip())
    if args.place:
        route = workers.reconcile(directory, run, rows, launch=(task, owner, row.revision, args.inventory))
        print(json.dumps(dict(brief=text, **route)))
    else:
        print(text)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host-id", action="version", version=host_id(), help="Print the local host and home")
    parser.add_argument("ticket", help="Canonical GitHub or GitLab issue URL")
    parser.add_argument("change", nargs="*", metavar="TASK REV OWNER STATE NOTE")
    parser.add_argument("--after", nargs="+", action="extend", default=[], metavar="TASK",
                        help="Wait for all listed tasks")
    parser.add_argument("--limit", type=int, help="Set the ticket capacity at start or request a tighter limit")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--start", action="store_true", help="Start one shared ticket attempt")
    actions.add_argument("--inspect", action="store_true", help="Show the ticket directory and active run")
    actions.add_argument("--release", action="store_true", help="Finish the current ticket attempt")
    actions.add_argument("--status", action="store_true", help="List unfinished work and pending follow-ups")
    actions.add_argument("--brief", nargs=3, metavar=("TASK", "OWNER", "REV"))
    parser.add_argument("--place", action="store_true", help="Place a new peer using T3 inventory on stdin")
    parser.add_argument("--blind", action="store_true", help="Omit handoff text from status")
    actions.add_argument("--queue", nargs=2, metavar=("TASK", "NOTE"), help="Register unclaimed work")
    actions.add_argument("--retire", nargs="+", metavar=("OWNER", "TASK=REV"))
    actions.add_argument("--post", nargs=4, metavar=("ID", "EDITOR", "KIND", "TEXT"))
    actions.add_argument("--edit", nargs=4, metavar=("ID", "REV", "EDITOR", "TEXT"))
    actions.add_argument("--delete", nargs=3, metavar=("ID", "REV", "EDITOR"))
    actions.add_argument("--search", nargs="?", const="", metavar="KEYWORD")
    parser.add_argument("--kind", help="Filter note searches by kind")
    args = parser.parse_args()
    notes = args.search is not None or args.post or args.edit or args.delete
    if args.limit is not None and args.limit < 1:
        parser.error("Expected a positive --limit")
    if args.blind and not args.status:
        parser.error("--blind requires --status")
    if args.place and not args.brief:
        parser.error("--place requires --brief")
    if args.kind is not None and args.search is None:
        parser.error("--kind requires --search")
    if args.start:
        if args.change or args.after or args.limit is None:
            parser.error("Use --start --limit N")
    elif notes or args.brief or args.status or args.retire or args.queue or args.inspect or args.release:
        if args.change or (args.after and not args.queue) or args.limit is not None:
            parser.error("Use one board operation at a time")
    elif len(args.change) != 5:
        parser.error("Expected TASK REV OWNER STATE NOTE and optional positive --limit")
    try:
        if args.place:
            args.inventory = json.load(sys.stdin)
        with locked(args.ticket, require_attempt=not (args.start or args.inspect)) as (directory, run):
            if args.start or args.inspect or args.release:
                attempt(directory, args, run)
            elif args.brief:
                brief(directory, args, run)
            elif notes:
                shared_notes(directory / "NOTES.md", args)
            else:
                tasks(directory / "WORK.md", args, run)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"work.py: {error}\n")


if __name__ == "__main__":
    main()
