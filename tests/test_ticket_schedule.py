import json
import signal
import subprocess
import sys
import time

from test_ticket_work import ISSUE, SCRIPT, TicketFixture

RESOURCES = SCRIPT.with_name("resources.py")


class ParallelTicketTest(TicketFixture):
    def setUp(self):
        super().setUp()
        self.other = ISSUE[:-1] + "2"
        claim = json.loads(self.update("--start", "--limit", "3", ticket=self.other))
        self.envs = {ISSUE: self.env, self.other: dict(self.env, DSTACK_ATTEMPT=claim["run"]["attempt"])}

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

    def test_two_tickets_can_use_the_default_build_slots_together(self):
        first = self.running("build")
        self.job(self.other, "--resource", "build", "--wait", "2", "--", "true")
        self.assertIsNone(first.poll())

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
