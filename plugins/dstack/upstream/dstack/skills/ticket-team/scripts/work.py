"""Update one ticket task without losing concurrent changes to WORK.md."""

import argparse
import fcntl
import os
from pathlib import Path
import tempfile


HEADER = (
    "# Ticket work\n\n"
    "| Task | Revision | Owner | State | Scope, dependency or handoff |\n"
    "| --- | --- | --- | --- | --- |\n"
)
STATES = ("working", "waiting", "open", "done")


def read_rows(path):
    if path.is_symlink():
        raise ValueError("Refusing to replace a WORK.md symlink")
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8")
    if not text.startswith(HEADER):
        raise ValueError("Unrecognized WORK.md format, preserving existing file")
    rows = {}
    for line in text[len(HEADER):].splitlines():
        if not line.startswith("| ") or not line.endswith(" |"):
            raise ValueError("Malformed WORK.md row")
        task, rev, owner, state, note = line[2:-2].split(" | ")
        if task in rows or state not in STATES or not rev.isdecimal() or int(rev) < 1:
            raise ValueError("Invalid or duplicate WORK.md row for " + task)
        rows[task] = (int(rev), owner, state, note)
    return rows


def update(path, args):
    rows = read_rows(path)
    rev, owner, state, _ = rows.get(args.task, (0, "-", "open", ""))
    if args.revision != rev:
        raise ValueError(f"{args.task} is at revision {rev} ({owner}, {state}). Reread WORK.md.")
    if state == "open":
        if args.state != "working":
            raise ValueError("Claim an open or new task as working first")
    elif owner != args.owner:
        raise ValueError(f"{args.task} belongs to {owner}. Coordinate a handoff first.")
    elif state == "done" and args.state != "open":
        raise ValueError("Reopen a completed task before claiming it again")

    owner = "-" if args.state == "open" else args.owner
    rows[args.task] = (rev + 1, owner, args.state, args.note)
    temp = tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False)
    try:
        with temp:
            temp.write(HEADER)
            for task, row in rows.items():
                temp.write(f"| {task} | " + " | ".join(map(str, row)) + " |\n")
        os.replace(temp.name, path)
    finally:
        Path(temp.name).unlink(missing_ok=True)
    print(f"{args.task} revision {rev + 1} ({owner}, {args.state})")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ticket", help="Directory name under ~/.t3/ticket-checks")
    parser.add_argument("task", help="Stable task ID")
    parser.add_argument("revision", type=int, help="Current row revision or 0 for a new task")
    parser.add_argument("owner", help="Current owner or new claimant")
    parser.add_argument("state", choices=STATES)
    parser.add_argument("note", help="Current scope, dependency or handoff")
    args = parser.parse_args()
    if args.ticket in ("", ".", "..") or "/" in args.ticket:
        parser.error("Expected a single ticket directory name")
    for value in (args.task, args.owner):
        if not value or value == "-" or "|" in value or any(c.isspace() for c in value):
            parser.error("Task and owner must be single identifiers without pipes")
    args.note = " ".join(args.note.split()).replace("|", "&#124;")
    if not args.note:
        parser.error("Provide a scope, dependency or handoff")
    directory = Path.home() / ".t3" / "ticket-checks" / args.ticket
    try:
        directory.mkdir(parents=True, mode=0o700, exist_ok=True)
        # The directory stays stable while an atomic rename replaces the board.
        fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            update(directory / "WORK.md", args)
        finally:
            os.close(fd)
    except (OSError, ValueError) as error:
        parser.exit(1, f"work.py: {error}\n")


if __name__ == "__main__":
    main()
