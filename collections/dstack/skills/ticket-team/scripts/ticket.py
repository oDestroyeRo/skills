"""One authoritative directory and lock per forge issue."""

from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import tempfile
from urllib.parse import urlsplit
import uuid


# Earlier runners used host-wide worker records and job locks. Keep their attempts separate.
RUN_VERSION = 3


def host_id():
    return f"{socket.gethostname().lower()}:{Path.home().resolve()}"


def forge_ref(url, *, request=False):
    link = urlsplit(url)
    path = link.path.rstrip("/").split("/")
    kinds = ("pull", "merge_requests") if request else ("issues",)
    if (link.scheme not in ("http", "https") or not link.hostname or link.username is not None
            or not re.fullmatch(r"[\w.-]+(?::[0-9]+)?", link.netloc)
            or len(path) < 5 or path[-2] not in kinds or not re.fullmatch("[0-9]+", path[-1])
            or int(path[-1]) < 1):
        raise ValueError("Expected a canonical GitHub or GitLab URL")
    parts = path[1:-2]
    if parts[-1] == "-":  # GitLab /namespace/project/-/issues/123
        parts.pop()
    if len(parts) < 2 or any(not re.fullmatch(r"[\w.-]+", s) or s in (".", "..") for s in parts):
        raise ValueError("Expected a repository namespace and name")
    host = link.hostname
    if link.port is not None and link.port != (443 if link.scheme == "https" else 80):
        host += f":{link.port}"
    return f"{host}/{'/'.join(parts).casefold()}", int(path[-1])


def issue_key(url):
    repo, number = forge_ref(url)
    return f"{repo}#{number}"


def write_atomic(path, text):
    temp = tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False)
    try:
        with temp:
            temp.write(text)
        os.replace(temp.name, path)
    finally:
        Path(temp.name).unlink(missing_ok=True)


def read_json(path):
    if path.is_symlink():
        raise ValueError(f"Refusing to follow a {path.name} symlink")
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Invalid {path.name}")
    return data


def history_entry(directory):
    history = directory / "history"
    if history.is_symlink():
        raise ValueError("Refusing a history symlink")
    dest = history / uuid.uuid4().hex
    dest.mkdir(parents=True, mode=0o700)
    return dest


@contextmanager
def directory_lock(directory):
    directory.mkdir(parents=True, mode=0o700, exist_ok=True)
    # Lock the directory so replacing any individual file keeps the lock valid.
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


@contextmanager
def locked(issue, *, require_attempt=True):
    if os.environ.get("DSTACK_TICKET_HOST") != host_id():
        raise ValueError("Run or relay this operation on the configured DSTACK_TICKET_HOST")
    key = issue_key(issue)
    digest = hashlib.sha256(key.encode()).hexdigest()
    directory = Path.home() / ".t3" / "ticket-checks" / digest
    with directory_lock(directory):
        run = read_json(directory / "RUN.json")
        if run is not None and (run["issue"] != key or run["host"] != host_id()
                                or not run["attempt"]
                                or type(run["limit"]) is not int or run["limit"] < 1):
            raise ValueError("Inconsistent ticket attempt")
        if require_attempt and run and (run.get("version") != RUN_VERSION or "owner" in run):
            raise ValueError("Finish and release this attempt with its original plugin version first")
        if require_attempt and (not run or run["attempt"] != os.environ.get("DSTACK_ATTEMPT")):
            raise ValueError("Missing or stale ticket attempt. Check --inspect and confirm the handoff.")
        yield directory, run
