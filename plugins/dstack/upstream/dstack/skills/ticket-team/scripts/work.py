"""Coordinate ticket tasks and shared notes without losing concurrent changes."""

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import tempfile
from typing import NamedTuple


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
    temp = tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False)
    try:
        with temp:
            temp.write(header)
            for key, row in rows.items():
                print(format_row(key, row), file=temp)
        os.replace(temp.name, path)
    finally:
        Path(temp.name).unlink(missing_ok=True)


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


def ready(rows, ticket):
    events = {}
    for key, row in rows.items():
        if row.state != "waiting" or not row.after or outstanding(rows, row):
            continue
        # A reopened prerequisite creates a new wake even if the waiter has not run.
        inputs = [(dep, rows[dep].revision) for dep in row.after.split()]
        identity = json.dumps([ticket, key, row.owner, row.revision, inputs]).encode()
        events[key] = dict(task=key, owner=row.owner, revision=row.revision,
                           clientRequestId="dstack-" + hashlib.sha256(identity).hexdigest())
    return events


def working_owners(rows):
    return {row.owner for row in rows.values() if row.state == "working"}


def change_task(rows, args):
    if args.queue:
        key, text = args.queue
        if identifier(key) in rows:
            raise ValueError(f"Task {key} already exists. Reread WORK.md.")
        rows[key] = Task(1, "-", "open", message(text))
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
    elif old.owner != owner:
        raise ValueError(f"{key} belongs to {old.owner}. Coordinate a handoff first.")
    elif old.state == "done" and state != "open":
        raise ValueError("Reopen a completed task before claiming it again")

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
    if args.limit is not None and state == "working":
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


def tasks(path, args):
    rows = read_rows(path, WORK)
    if args.status:
        active = sorted(working_owners(rows))
        print(f"Working owners ({len(active)})", *active)
        for key, row in rows.items():
            if row.state != "done":
                print(format_row(key, row._replace(after=" ".join(outstanding(rows, row)))))
        events = ready(rows, args.ticket)
    else:
        before = ready(rows, args.ticket)
        result = retire(rows, args) if args.retire else change_task(rows, args)
        events = {key: event for key, event in ready(rows, args.ticket).items()
                  if before.get(key) != event}
        write_rows(path, WORK, rows)
        print(result)
    for event in events.values():
        print("WAKE", json.dumps(event))


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("ticket", help="Directory name under ~/.t3/ticket-checks")
    parser.add_argument("change", nargs="*", metavar="TASK REV OWNER STATE NOTE")
    parser.add_argument("--after", nargs="+", action="extend", default=[], metavar="TASK",
                        help="Wait for all listed tasks")
    parser.add_argument("--limit", type=int, help="Maximum distinct working owners when claiming or resuming")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--status", action="store_true", help="List active work and pending wakes")
    actions.add_argument("--queue", nargs=2, metavar=("TASK", "NOTE"), help="Register unclaimed work")
    actions.add_argument("--retire", nargs="+", metavar=("OWNER", "TASK=REV"))
    actions.add_argument("--post", nargs=4, metavar=("ID", "EDITOR", "KIND", "TEXT"))
    actions.add_argument("--edit", nargs=4, metavar=("ID", "REV", "EDITOR", "TEXT"))
    actions.add_argument("--delete", nargs=3, metavar=("ID", "REV", "EDITOR"))
    actions.add_argument("--search", nargs="?", const="", metavar="KEYWORD")
    parser.add_argument("--kind", help="Filter note searches by kind")
    args = parser.parse_args()
    if args.ticket in ("", ".", "..") or "/" in args.ticket:
        parser.error("Expected a single ticket directory name")
    notes = args.search is not None or args.post or args.edit or args.delete
    if args.kind is not None and args.search is None:
        parser.error("--kind requires --search")
    if notes or args.status or args.retire or args.queue:
        if args.change or args.after or args.limit is not None:
            parser.error("Use one board operation at a time")
    elif len(args.change) != 5 or (args.limit is not None and args.limit < 1):
        parser.error("Expected TASK REV OWNER STATE NOTE and optional positive --limit")
    directory = Path.home() / ".t3" / "ticket-checks" / args.ticket
    try:
        directory.mkdir(parents=True, mode=0o700, exist_ok=True)
        # The directory stays stable while an atomic rename replaces either table.
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            if notes:
                shared_notes(directory / "NOTES.md", args)
            else:
                tasks(directory / "WORK.md", args)
        finally:
            os.close(fd)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"work.py: {error}\n")


if __name__ == "__main__":
    main()
