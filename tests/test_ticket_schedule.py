from concurrent.futures import ThreadPoolExecutor
import json
import signal
import subprocess
import sys
import time

from test_ticket_work import ISSUE, SCRIPT, TicketFixture

RESOURCES = SCRIPT.with_name("resources.py")


def worker(name, cpu=4, memory=8, disk=16):
    return dict(environmentId=name, projectId=name + "-project", freeCpus=cpu,
                memoryAvailableGb=memory, diskFreeGb=disk)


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

    def placement(self, task, *machines, issue=ISSUE, revision=1, owner=None, success=True,
                  repository="github.com/team/demo"):
        cmd = [sys.executable, str(SCRIPT), issue, "--brief", task, owner or task, str(revision), "--place"]
        data = json.dumps(dict(repository=repository, workers=machines))
        proc = subprocess.run(cmd, env=self.envs[issue], input=data, capture_output=True, text=True, timeout=10)
        self.assertEqual(proc.returncode == 0, success, proc.stdout + proc.stderr)
        return json.loads(proc.stdout) if success else proc.stderr

    def claim(self, task, issue=ISSUE):
        subprocess.run([sys.executable, str(SCRIPT), issue, task, "0", task, "working", "New peer"],
                       env=self.envs[issue], check=True, capture_output=True)

    def test_simultaneous_tickets_share_worker_capacity_and_replays_keep_the_destination(self):
        candidates = [worker("big", cpu=1.9), worker("small", cpu=1)]
        self.claim("a")
        self.claim("b", self.other)
        with ThreadPoolExecutor(max_workers=2) as pool:
            a = pool.submit(self.placement, "a", *candidates)
            b = pool.submit(self.placement, "b", *candidates, issue=self.other)
            routes = [a.result(), b.result()]
        self.assertEqual({p["target"]["environmentId"] for p in routes}, {"big", "small"})
        self.claim("c")
        self.assertIsNone(self.placement("c", *candidates)["target"])
        replay = self.placement("a", worker("new"))
        self.assertEqual(replay, dict(routes[0], replay=True))
        self.update("a", "1", "a", "open", "Launch failed before starting")
        self.update("a", "2", "new", "working", "Retry")
        retry = self.placement("a", *candidates, revision=3, owner="new")
        self.assertNotEqual(retry["clientRequestId"], replay["clientRequestId"])
        self.assertEqual(retry["target"], replay["target"])

    def test_waiting_peer_holds_its_slot_until_retirement_or_completion(self):
        options = [worker("a", memory=2), worker("b", disk=1, cpu=2)]
        for task in ("first", "second", "third", "fourth", "fifth"):
            self.claim(task)
        self.assertEqual(self.placement("first", *options)["target"]["environmentId"], "a")
        self.assertEqual(self.placement("second", *options)["target"]["environmentId"], "b")
        self.update("second", "1", "second", "waiting", "External event")
        self.assertEqual(self.placement("third", *options)["target"]["environmentId"], "a")
        self.assertIsNone(self.placement("fourth", *options)["target"])
        self.update("second", "2", "second", "working", "Resumed")
        self.assertIsNone(self.placement("fifth", *options)["target"])
        self.update("--retire", "second", "second=3")
        self.claim("sixth")
        self.assertEqual(self.placement("sixth", *options)["target"]["environmentId"], "b")

    def test_idle_peer_reacquires_its_original_machine_before_reuse(self):
        machine = worker("a", cpu=1)
        self.claim("first")
        first = self.placement("first", machine)
        self.update("first", "1", "first", "done", "Finished")
        self.claim("second")
        self.assertEqual(self.placement("second", machine)["target"], first["target"])
        self.update("again", "0", "first", "working", "New task")
        self.placement("again", machine, worker("b"), owner="first", success=False)
        self.update("second", "1", "second", "done", "Finished")
        self.placement("again", worker("b"), owner="first", success=False)
        route = self.placement("again", machine, worker("b"), owner="first")
        self.assertTrue(route["reuse"])
        self.assertNotEqual(route["clientRequestId"], first["clientRequestId"])
        self.assertEqual(route["target"], first["target"])
        self.claim("third")
        self.assertIsNone(self.placement("third", machine)["target"])
        self.update("again", "1", "first", "done", "Finished")
        self.update("third", "1", "third", "done", "Finished")
        self.update("--release")
        self.assertEqual(json.loads((self.directory.parent / "capacity/workers.json").read_text()), {})

    def test_status_recovers_interruption_between_board_and_capacity_writes(self):
        self.claim("first")
        machine = worker("a", cpu=1)
        self.placement("first", machine)
        pool = self.directory.parent / "capacity/workers.json"
        before = pool.read_bytes()
        self.update("first", "1", "first", "done", "Finished")
        pool.write_bytes(before)
        self.update("--status", "--blind")
        self.claim("next", self.other)
        route = self.placement("next", machine, issue=self.other)
        self.assertEqual(route["target"]["environmentId"], "a")

    def test_placement_requires_a_current_claim_attempt_and_valid_repository_inventory(self):
        self.claim("a")
        for changes in [dict(owner="another"), dict(revision=2), dict(repository="github.com/other/demo")]:
            self.placement("a", worker("ok"), success=False, **changes)
        for invalid in [[worker("")], [worker("x", cpu=0)], [worker("x", memory=float("nan"))],
                        [worker("x"), worker("x")], [dict(environmentId="x", projectId="p")]]:
            self.placement("a", *invalid, success=False)
        self.envs[ISSUE] = self.envs[self.other]
        self.placement("a", worker("ok"), success=False)
        self.envs[ISSUE] = self.env
        self.assertIsNone(self.placement("a")["target"])
        self.update("a", "1", "a", "done", "Finished")
        self.placement("a", worker("ok"), revision=2, success=False)
        self.assertEqual(json.loads((self.directory.parent / "capacity/workers.json").read_text()), {})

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
