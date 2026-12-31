"""Isolate benchmarks and bound the lifetime of a ticket command and its fixtures."""

import argparse
from contextlib import contextmanager, ExitStack
import fcntl
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import uuid

sys.dont_write_bytecode = True
from ticket import locked


def options(parser):
    parser.add_argument("--resource", choices=("light", "build", "service", "browser", "benchmark"),
                        default="build")
    parser.add_argument("--timeout", type=int, default=3600, help="Execution deadline in seconds")
    parser.add_argument("--wait", type=int, default=3600, help="Admission deadline in seconds")
    parser.add_argument("--cleanup", help="One executable for external fixtures, run even on cancellation")


def interrupt(signum, frame):
    raise InterruptedError(f"Interrupted by {signal.Signals(signum).name}")


@contextmanager
def capacity(args):
    if min(args.timeout, args.wait) < 1:
        raise ValueError("Timeout and admission wait must be positive")
    with locked(args.ticket) as (directory, _):
        root = directory.parent / "capacity"
        root.mkdir(mode=0o700, exist_ok=True)

    with ExitStack() as stack:
        def handle(name):
            fd = os.open(root / name, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
            stack.callback(os.close, fd)
            return fd

        for signum in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT, signal.SIGALRM):
            stack.callback(signal.signal, signum, signal.signal(signum, interrupt))
        signal.alarm(args.wait)
        stack.callback(signal.alarm, 0)
        # A waiting benchmark bars later entrants. The kernel releases locks on exit.
        admission = handle("admission")
        fcntl.flock(admission, fcntl.LOCK_EX)
        fcntl.flock(handle("jobs"), fcntl.LOCK_EX if args.resource == "benchmark" else fcntl.LOCK_SH)
        signal.alarm(0)
        fcntl.flock(admission, fcntl.LOCK_UN)
        with locked(args.ticket):
            pass  # A queued job must still belong to this attempt.
        yield


def stop_group(child):
    # Descendants can outlive both a failed command and a successful shell.
    try:
        os.killpg(child.pid, signal.SIGTERM)
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            child.poll()
            os.killpg(child.pid, 0)
            time.sleep(.05)
        os.killpg(child.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    child.wait()


def run_job(args, command, cwd, env):
    env = dict(env, DSTACK_JOB_ID=uuid.uuid4().hex)
    cancelled = None
    running = False

    def cancel(signum, frame):
        nonlocal cancelled
        cancelled = signum
        if running:
            interrupt(signum, frame)

    def process(argv, timeout, cleanup=False):
        nonlocal running
        child = subprocess.Popen(argv, cwd=cwd, env=env, start_new_session=True)
        try:
            running = not cleanup
            if cancelled and running:
                interrupt(cancelled, None)
            return child.wait(timeout=timeout)
        finally:
            running = False
            stop_group(child)

    # Defer cancellation during spawn and teardown. A second signal must not
    # release the lease while an external fixture or a child is still running.
    with ExitStack() as stack:
        for signum in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            stack.callback(signal.signal, signum, signal.signal(signum, cancel))
        try:
            code = process(command, args.timeout)
        finally:
            if args.cleanup and process([args.cleanup], 60, cleanup=True) != 0:
                raise ValueError("External fixture cleanup failed")
        if cancelled:
            interrupt(cancelled, None)
        return code


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("ticket")
    options(parser)
    argv = sys.argv[1:]
    split = argv.index("--") if "--" in argv else len(argv)
    args = parser.parse_args(argv[:split])
    command = argv[split + 1:]
    if not command:
        parser.error("Provide -- followed by a command")
    try:
        with capacity(args):
            env = dict(os.environ)
            for name in ("DSTACK_ATTEMPT", "DSTACK_TICKET_HOST"):
                env.pop(name, None)
            sys.exit(run_job(args, command, Path.cwd(), env))
    except (ValueError, OSError, subprocess.TimeoutExpired) as error:
        parser.exit(1, f"resources.py: {error}\n")


if __name__ == "__main__":
    main()
