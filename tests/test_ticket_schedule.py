import json
import signal
import subprocess
import sys
import time

from test_ticket_work import ISSUE, SCRIPT, TicketFixture

SCHEDULE = SCRIPT.with_name("schedule.py")
RESOURCES = SCRIPT.with_name("resources.py")


class ScheduleTest(TicketFixture):
    def setUp(self):
        super().setUp()
        self.other = ISSUE[:-1] + "2"
        self.envs = {ISSUE: self.env}
        self.claim(self.other)

    def claim(self, issue):
        run = json.loads(self.update("--start", "--limit", "3", ticket=issue))["run"]
        self.envs[issue] = dict(self.env, DSTACK_ATTEMPT=run["attempt"])

    def start_schedule(self, issue, action, *args, base="main"):
        return subprocess.Popen([sys.executable, str(SCHEDULE), issue, action, "--base", base, *args],
                                env=self.envs[issue], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def schedule(self, *args, success=True, **kwargs):
        proc = self.start_schedule(*args, **kwargs)
        output, err = proc.communicate(timeout=10)
        self.assertEqual(proc.returncode == 0, success, output + err)
        if success:
            lines = output.splitlines()
            return json.loads(lines[0]), [json.loads(line[5:]) for line in lines[1:]]

    def test_concurrent_fifo_and_advance_notification_are_per_target(self):
        jobs = [self.start_schedule(i, "join") for i in self.envs]
        for job in jobs:
            out, err = job.communicate(timeout=10)
            self.assertEqual(job.returncode, 0, out + err)
        order = sorted(self.envs, key=lambda i: self.schedule(i, "status")[0]["position"])
        first, second = order
        self.assertTrue(self.schedule(first, "join")[0]["ready"])
        self.assertEqual(self.schedule(second, "join")[0]["position"], 2)
        different = ISSUE.replace("/demo/", "/other/")
        self.claim(different)
        self.assertTrue(self.schedule(different, "join")[0]["ready"])
        self.assertTrue(self.schedule(second, "join", base="stable")[0]["ready"])
        self.update("--release", success=False)
        _, events = self.schedule(first, "advance", "--head", "b" * 40)
        self.assertEqual(events[0]["attempt"], self.envs[second]["DSTACK_ATTEMPT"])
        self.assertEqual(self.schedule(first, "advance", "--head", "b" * 40)[1], [])
        _, events = self.schedule(first, "leave")
        self.assertEqual(len(events), 1)
        self.assertEqual(self.schedule(first, "status")[1], events)
        self.assertTrue(self.schedule(second, "status")[0]["ready"])
        self.envs[first] = dict(self.envs[first], DSTACK_ATTEMPT="stale")
        self.schedule(first, "join", success=False)

    def test_yield_does_not_reassign_shared_failure(self):
        self.schedule(ISSUE, "join")
        self.schedule(self.other, "join")
        self.schedule(ISSUE, "claim", "--key", "test")
        state, events = self.schedule(ISSUE, "yield")
        self.assertEqual(state["failures"]["test"][0]["attempt"], self.env["DSTACK_ATTEMPT"])
        self.assertEqual(events[0]["attempt"], self.envs[self.other]["DSTACK_ATTEMPT"])
        self.assertTrue(self.schedule(self.other, "status")[0]["ready"])
        self.assertEqual(self.schedule(ISSUE, "join")[0]["position"], 2)
        self.schedule(ISSUE, "resolve", "--key", "test")
        self.schedule(ISSUE, "leave")
        self.update("--release")

    def test_shared_failure_has_one_owner_and_releases_waiters(self):
        key = ("--key", "report/dependency-1")
        self.schedule(ISSUE, "join")
        self.schedule(self.other, "join")
        self.schedule(ISSUE, "claim", *key)
        state, _ = self.schedule(self.other, "claim", *key)
        group = state["failures"][key[1]]
        self.assertEqual(group, [dict(issue=f"github.com/team/demo#{i}", attempt=env["DSTACK_ATTEMPT"])
                                 for i, env in enumerate(self.envs.values(), 1)])
        self.assertIsNone(state["position"])
        self.schedule(self.other, "join", success=False)
        self.schedule(self.other, "resolve", *key, success=False)
        _, events = self.schedule(ISSUE, "resolve", *key)
        self.assertEqual(events[0]["owner"], group[1]["issue"])
        self.assertEqual(self.schedule(ISSUE, "status")[1], events)
        self.assertEqual(self.schedule(self.other, "join")[0]["position"], 2)
        self.schedule(ISSUE, "claim", *key)
        self.schedule(self.other, "claim", *key)
        self.schedule(ISSUE, "leave")
        self.assertEqual(self.schedule(self.other, "status")[0]["failures"][key[1]], group[1:])
        self.update("--release")

    def test_brief_is_checked_and_redacts_notes(self):
        self.update("review", "0", "peer-1", "working", "Do not disclose this note")
        self.update("--post", "secret", "peer-2", "finding", "Do not disclose this finding")
        self.update("--brief", "review", "peer-1", "0", success=False)
        self.update("--brief", "review", "wrong", "1", success=False)
        brief = self.update("--brief", "review", "peer-1", "1")
        self.assertIn("verify.py brief", brief)
        self.assertIn(self.env["DSTACK_ATTEMPT"], brief)
        self.assertNotIn("Do not disclose", brief + self.update("--status", "--blind"))
        self.assertIn("Do not disclose this note", self.update("--status"))

    def start_job(self, issue, *args):
        proc = subprocess.Popen([sys.executable, str(RESOURCES), issue, *args],
                                env=self.envs[issue], cwd=self.directory,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

        def stop():
            if proc.poll() is None:
                proc.terminate()
            proc.communicate(timeout=10)
        self.addCleanup(stop)
        return proc

    def job(self, issue, *args, success=True):
        proc = self.start_job(issue, *args)
        out, err = proc.communicate(timeout=10)
        self.assertEqual(proc.returncode == 0, success, out + err)
        return out if success else err

    def running(self, resource, code=""):
        proc = self.start_job(ISSUE, "--resource", resource, "--", sys.executable, "-c",
                              "import time,os; " + code + "print('started',flush=True); time.sleep(7)")
        self.assertEqual(proc.stdout.readline().strip(), "started")
        return proc

    def test_machine_budget_applies_across_tickets_and_benchmarks_are_exclusive(self):
        self.job(ISSUE, "--", "true")
        self.job(ISSUE, "--set-slots", "1")
        one = self.running("service")
        self.job(self.other, "--resource", "light", "--", "true")
        self.job(self.other, "--resource", "browser", "--wait", "1", "--", "true", success=False)
        self.job(self.other, "--resource", "benchmark", "--wait", "1", "--", "true", success=False)
        one.terminate()
        one.communicate(timeout=8)
        self.job(self.other, "--resource", "build", "--", "true")
        bench = self.running("benchmark")
        self.job(self.other, "--resource", "light", "--wait", "1", "--", "true", success=False)
        bench.terminate()
        bench.communicate(timeout=8)
        self.job(self.other, "--resource", "service", "--", "true")

    def test_timeout_and_signal_clean_process_groups_and_external_fixtures(self):
        cleanup = self.directory / "cleanup"
        cleanup.write_text('#!/bin/sh\ntouch cleaning\nsleep .3\nprintf "%s" "$DSTACK_JOB_ID" > cleaned\n')
        cleanup.chmod(0o700)
        code = """import os,signal,sys,time
from pathlib import Path
if os.fork() == 0:
    def done(*args):
        Path('stopped').touch()
        sys.exit(0)
    signal.signal(signal.SIGTERM,done)
    Path('started').write_text(os.environ['DSTACK_JOB_ID'])
    time.sleep(30)
else:
    time.sleep(30)
"""
        for mode in ("timeout", "interrupt"):
            proc = self.start_job(ISSUE, "--timeout", "1" if mode == "timeout" else "10",
                                  "--cleanup", str(cleanup), "--", sys.executable, "-c", code)
            started = self.directory / "started"
            if mode == "interrupt":
                deadline = time.monotonic() + 4
                while not started.exists() and time.monotonic() < deadline:
                    time.sleep(.02)
                proc.send_signal(signal.SIGTERM)
                while not (self.directory / "cleaning").exists() and time.monotonic() < deadline:
                    time.sleep(.02)
                self.assertTrue((self.directory / "cleaning").exists())
                proc.send_signal(signal.SIGTERM)
            proc.communicate(timeout=8)
            self.assertNotEqual(proc.returncode, 0)
            self.assertTrue((self.directory / "stopped").is_file())
            self.assertTrue(started.read_text())
            self.assertEqual((self.directory / "cleaned").read_text(), started.read_text())
            for name in ("started", "cleaned", "stopped", "cleaning"):
                (self.directory / name).unlink()
        self.job(ISSUE, "--cleanup", "false", "--", "true", success=False)
