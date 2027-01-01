from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
import os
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
                       env=self.envs[issue], check=True, capture_output=True, timeout=10)

    def test_other_ticket_and_legacy_host_locks_cannot_block_placement_or_jobs(self):
        self.claim("first")
        self.claim("second", self.other)
        self.placement("first", worker("a"))
        legacy = self.directory.parent / "capacity"
        legacy.mkdir(exist_ok=True)
        for directory in (self.directory, legacy):
            fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
            self.addCleanup(os.close, fd)
            fcntl.flock(fd, fcntl.LOCK_EX)
            for name in ("admission", "jobs"):
                file = (directory / name).open("a")
                self.addCleanup(file.close)
                fcntl.flock(file, fcntl.LOCK_EX)
        route = self.placement("second", worker("a"), worker("b"), issue=self.other)
        self.assertEqual(route["target"]["environmentId"], "b")
        self.job(self.other, "--resource", "benchmark", "--wait", "1", "--", "true")

    def test_simultaneous_tickets_keep_distinct_placements_for_the_same_peer_id(self):
        self.claim("peer")
        self.claim("peer", self.other)
        with ThreadPoolExecutor(max_workers=2) as pool:
            a = pool.submit(self.placement, "peer", worker("left"))
            b = pool.submit(self.placement, "peer", worker("right"), issue=self.other)
            first, second = a.result(), b.result()
        self.assertNotEqual(first["clientRequestId"], second["clientRequestId"])
        self.assertEqual(self.placement("peer"), dict(first, replay=True))
        self.update("peer", "1", "peer", "done", "Finished")
        self.update("--release")
        self.assertEqual(self.placement("peer", issue=self.other), dict(second, replay=True))

    def test_concurrent_placement_of_one_claim_replays_one_launch(self):
        self.claim("peer")
        with ThreadPoolExecutor(max_workers=2) as pool:
            launches = [pool.submit(self.placement, "peer", worker(name)) for name in ("a", "b")]
        first, replay = sorted((job.result() for job in launches), key=lambda route: route["replay"])
        self.assertFalse(first["replay"])
        self.assertEqual(replay, dict(first, replay=True))

    def test_unreadable_assignments_affect_only_their_own_ticket(self):
        self.claim("first")
        self.placement("first", worker("a"))
        path = self.directory / "WORKERS.json"
        stale = dict(json.loads(path.read_text()), attempt="previous")
        for data in (json.dumps(stale), "{}", "incomplete"):
            path.write_text(data)
            self.placement("first", worker("a"), success=False)
            self.assertEqual(path.read_text(), data)
        self.claim("second", self.other)
        route = self.placement("second", worker("a"), worker("b"), issue=self.other)
        self.assertEqual(route["target"]["environmentId"], "a")
        self.assertEqual(path.read_text(), "incomplete")

    def test_tickets_balance_using_published_assignments_without_capping_workers(self):
        candidates = [worker("big", cpu=1.9), worker("small", cpu=1)]
        self.claim("a")
        self.claim("b", self.other)
        first = self.placement("a", *candidates)
        second = self.placement("b", *candidates, issue=self.other)
        self.assertEqual(first["target"]["environmentId"], "big")
        self.assertEqual(second["target"]["environmentId"], "small")
        self.claim("c")
        self.assertEqual(self.placement("c", *candidates)["target"],
                         dict(environmentId="big", projectId="big-project"))
        replay = self.placement("a", worker("new"))
        self.assertEqual(replay, dict(first, replay=True))
        self.update("a", "1", "a", "open", "Launch failed before starting")
        self.update("a", "2", "new", "working", "Retry")
        retry = self.placement("a", *candidates, revision=3, owner="new")
        self.assertNotEqual(retry["clientRequestId"], replay["clientRequestId"])
        self.assertEqual(retry["target"], replay["target"])

    def test_waiting_peer_counts_for_balancing_until_retirement(self):
        options = [worker("a", memory=2), worker("b", disk=1, cpu=2)]
        for task in ("first", "second", "third", "fourth", "fifth"):
            self.claim(task)
        self.assertEqual(self.placement("first", *options)["target"]["environmentId"], "a")
        self.assertEqual(self.placement("second", *options)["target"]["environmentId"], "b")
        self.update("second", "1", "second", "waiting", "External event")
        self.assertEqual(self.placement("third", *options)["target"]["environmentId"], "a")
        self.assertEqual(self.placement("fourth", *options)["target"]["environmentId"], "b")
        self.update("second", "2", "second", "working", "Resumed")
        self.update("--retire", "second", "second=3")
        self.assertEqual(self.placement("fifth", *options)["target"]["environmentId"], "b")

    def test_idle_peer_reuses_its_healthy_machine_even_with_other_assignments(self):
        machine = worker("a", cpu=1, memory=1, disk=1)
        self.claim("first")
        first = self.placement("first", machine)
        self.update("first", "1", "first", "done", "Finished")
        self.claim("second")
        self.assertEqual(self.placement("second", machine)["target"], first["target"])
        self.update("again", "0", "first", "working", "New task")
        self.placement("again", worker("b"), owner="first", success=False)
        route = self.placement("again", machine, worker("b"), owner="first")
        self.assertTrue(route["reuse"])
        self.assertNotEqual(route["clientRequestId"], first["clientRequestId"])
        self.assertEqual(route["target"], first["target"])
        self.claim("third")
        self.assertEqual(self.placement("third", machine)["target"], first["target"])
        self.update("second", "1", "second", "done", "Finished")
        self.update("again", "1", "first", "done", "Finished")
        self.update("third", "1", "third", "done", "Finished")
        self.update("--release")
        self.assertFalse((self.directory / "WORKERS.json").exists())

    def test_status_recovers_interruption_between_board_and_assignment_writes(self):
        self.claim("first")
        machine = worker("a", cpu=1)
        self.placement("first", machine)
        assignments = self.directory / "WORKERS.json"
        before = assignments.read_bytes()
        self.update("first", "1", "first", "done", "Finished")
        assignments.write_bytes(before)
        self.update("--status", "--blind")
        self.claim("next", self.other)
        route = self.placement("next", machine, worker("b", cpu=1, memory=1), issue=self.other)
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
        self.assertFalse((self.directory / "WORKERS.json").exists())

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

    def test_build_service_and_browser_can_run_together_across_tickets(self):
        build = self.running("build")
        service = self.running("service")
        self.job(self.other, "--resource", "browser", "--wait", "2", "--", "true")
        self.assertIsNone(build.poll())
        self.assertIsNone(service.poll())

    def test_existing_slot_setting_no_longer_limits_jobs(self):
        slots = self.directory.parent / "capacity" / "slots"
        slots.parent.mkdir(exist_ok=True)
        slots.write_text("1\n")
        service = self.running("service")
        self.job(self.other, "--wait", "2", "--", "true")
        self.assertIsNone(service.poll())
        self.assertEqual(slots.read_text(), "1\n")

    def test_benchmark_does_not_block_any_job_on_another_ticket(self):
        bench = self.running("benchmark")
        for resource in ("light", "build", "browser", "service", "benchmark"):
            with self.subTest(resource=resource):
                self.job(self.other, "--resource", resource, "--wait", "1", "--", "true")
                self.assertIsNone(bench.poll())

    def test_benchmarks_remain_exclusive_within_their_ticket(self):
        one = self.running("service")
        self.job(ISSUE, "--resource", "light", "--", "true")
        self.job(self.other, "--resource", "benchmark", "--wait", "1", "--", "true")
        blocked = self.job(ISSUE, "--resource", "benchmark", "--wait", "1", "--", "true", success=False)
        self.assertIn("SIGALRM", blocked)
        one.terminate()
        one.communicate(timeout=8)
        self.job(ISSUE, "--resource", "build", "--", "true")
        bench = self.running("benchmark")
        for resource in ("light", "build", "benchmark"):
            blocked = self.job(ISSUE, "--resource", resource, "--wait", "1", "--", "true", success=False)
            self.assertIn("SIGALRM", blocked)
        bench.terminate()
        bench.communicate(timeout=8)
        self.job(ISSUE, "--resource", "service", "--", "true")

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
