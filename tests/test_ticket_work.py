import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "collections/dstack/skills/ticket-team/scripts/work.py"


class TicketWorkTest(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.env = dict(os.environ, HOME=home.name)
        self.directory = Path(home.name) / ".t3/ticket-checks/demo-1"
        self.board = self.directory / "WORK.md"
        self.notes = self.directory / "NOTES.md"

    def start(self, *args, ticket="demo-1"):
        return subprocess.Popen([sys.executable, str(SCRIPT), ticket, *args], env=self.env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def update(self, *args, success=True, **kwargs):
        process = self.start(*args, **kwargs)
        out, err = process.communicate(timeout=10)
        self.assertEqual(process.returncode == 0, success, out + err)
        return out if success else err

    def wakes(self, *args):
        return [json.loads(line[5:]) for line in self.update(*args).splitlines()
                if line.startswith("WAKE ")]

    def test_concurrent_claims_preserve_independent_work_and_reject_duplicates(self):
        tasks = ["C1", "C2", "C3", "C4", "C1", "C1"]
        processes = [self.start(task, "0", f"builder/{i}", "working", "Investigate")
                     for i, task in enumerate(tasks)]
        for process in processes:
            process.communicate(timeout=10)
        self.assertEqual(sum(p.returncode == 0 for p in processes), 4)
        rows = self.board.read_text()
        for task in set(tasks):
            self.assertEqual(rows.count(f"| {task} |"), 1)

    def test_wait_resume_handoff_and_stale_updates(self):
        self.directory.mkdir(parents=True)
        checks = self.directory / "CHECKS.md"
        checks.write_text("Independent evidence\n")
        self.update("C7", "0", "builder/a", "working", "Read retry policy")
        self.update("C7", "1", "builder/a", "waiting", "Await API decision")
        waiting = self.board.read_bytes()
        self.update("C7", "2", "builder/b", "working", "Take over", success=False)
        self.update("C7", "1", "builder/a", "done", "Stale result", success=False)
        self.assertEqual(self.board.read_bytes(), waiting)
        self.update("C7", "2", "builder/a", "working", "API ready")
        self.update("C7", "3", "builder/a", "open", "Retry policy agreed")
        self.update("C7", "4", "builder/b", "working", "Implement retry")
        self.update("C7", "5", "builder/b", "done", "See retry.py at abc123")
        self.assertIn("| C7 | 6 | builder/b | done |", self.board.read_text())
        self.assertNotIn("Await API decision", self.board.read_text())
        self.assertEqual(checks.read_text(), "Independent evidence\n")

    def test_invalid_updates_preserve_files_and_stay_inside_ticket(self):
        self.update("C1", "0", "planner", "working", "Research", ticket="../outside", success=False)
        self.assertFalse((self.directory.parent.parent / "outside").exists())
        self.update("C1", "0", "planner", "done", "Skipped", success=False)
        self.assertFalse(self.board.exists())
        self.directory.mkdir(parents=True, exist_ok=True)
        self.board.write_text("Existing notes\n")
        self.update("C1", "0", "planner", "working", "Research", success=False)
        self.assertEqual(self.board.read_text(), "Existing notes\n")

    def test_note_cannot_add_a_second_row(self):
        self.update("C1", "0", "planner", "working", "A | B\n| C2 | 1 | owner | done | X |")
        self.update("C2", "0", "planner", "working", "Read contract")
        self.assertEqual(self.board.read_text().count("| C2 |"), 1)

    def test_recheck_requires_reopening_completed_work(self):
        self.update("C1", "0", "checker", "working", "Check abc123")
        self.update("C1", "1", "checker", "done", "Examined abc123")
        self.update("C1", "2", "checker", "working", "Recheck def456", success=False)
        self.update("C1", "2", "checker", "open", "Head changed to def456")
        self.update("C1", "3", "checker/probe", "working", "Recheck def456")
        self.assertIn("| C1 | 4 | checker/probe | working | Recheck def456 |", self.board.read_text())

    def test_refuses_to_follow_ticket_or_board_symlink(self):
        other = self.directory.parent / "demo-2"
        other.mkdir(parents=True)
        self.directory.symlink_to(other, target_is_directory=True)
        self.update("C1", "0", "planner", "working", "Research", success=False)
        self.assertFalse((other / "WORK.md").exists())
        self.directory.unlink()
        self.directory.mkdir()
        self.board.symlink_to(other / "WORK.md")
        self.update("C1", "0", "planner", "working", "Research", success=False)
        self.assertTrue(self.board.is_symlink())
        self.assertFalse((other / "WORK.md").exists())

    def test_shared_notes_are_current_searchable_and_independent_of_claims(self):
        self.update("C1", "0", "builder", "working", "Agree on retry policy")
        claims = self.board.read_bytes()
        checks = self.directory / "CHECKS.md"
        checks.write_text("Checker only\n")
        self.update("--post", "N1", "builder", "contract", "Retry | after\n3 seconds")
        self.update("--post", "N2", "planner", "finding", "Retry failures")
        self.update("--post", "N1", "planner", "finding", "Duplicate", success=False)
        self.assertEqual(len(self.update("--search", "retry").splitlines()), 2)
        self.update("--edit", "N1", "1", "planner", "Retry once")
        self.update("--delete", "N1", "1", "builder", success=False)
        hits = self.update("--search", "RETRY", "--kind", "contract")
        self.assertIn("| N1 | 2 | planner | contract | Retry once |", hits)
        self.assertNotIn("failures", hits)
        self.assertEqual(self.update("--search", "seconds"), "")
        self.update("--delete", "N1", "2", "builder")
        self.assertNotIn("Retry once", self.notes.read_text())
        self.assertNotIn("N1", self.update("--search"))
        self.update("--edit", "N1", "3", "planner", "Revive", success=False)
        self.update("--post", "N1", "builder", "contract", "Reuse", success=False)
        self.assertIn("N2", self.update("--search", "--kind", "finding"))
        self.assertEqual(self.board.read_bytes(), claims)
        self.assertEqual(checks.read_text(), "Checker only\n")

    def test_note_conflict_and_unrecognized_files(self):
        self.update("--post", "N", "planner", "finding", "v1")
        jobs = [self.start("--edit", "N", "1", user, user) for user in ("one", "two")]
        for job in jobs:
            job.communicate(timeout=10)
        self.assertEqual(sorted(job.returncode for job in jobs), [0, 1])
        self.assertIn("| N | 2 |", self.update("--search"))
        self.notes.write_text("Existing unrelated notes\n")
        self.update("--post", "N", "planner", "finding", "v2", success=False)
        self.assertEqual(self.notes.read_text(), "Existing unrelated notes\n")
        self.notes.unlink()
        self.notes.symlink_to(self.directory / "CHECKS.md")
        self.update("--delete", "N", "2", "planner", success=False)
        self.assertTrue(self.notes.is_symlink())
        self.assertFalse((self.directory / "CHECKS.md").exists())

    def test_wake_only_after_last_dependency_and_recover_after_reopen(self):
        for task in ("A", "B", "C"):
            self.update(task, "0", "builder/" + task, "working", "Build")
        self.assertFalse(self.wakes("C", "1", "builder/C", "waiting", "Need both",
                                    "--after", "A", "--after", "B"))
        self.assertFalse(self.wakes("B", "1", "builder/B", "done", "Ready"))
        self.assertIn("still needs A\n", self.update("C", "2", "builder/C", "working", "Early", success=False))
        self.assertIn("| C | 2 | builder/C | waiting | Need both | A |", self.update("--status"))
        self.update("C", "2", "builder/C", "done", "Early", success=False)
        wake, = self.wakes("A", "1", "builder/A", "done", "Ready")
        self.assertEqual((wake["owner"], wake["task"], wake["revision"]), ("builder/C", "C", 2))
        self.assertEqual(self.wakes("--status"), [wake])
        self.assertFalse(self.wakes("X", "0", "planner", "working", "Unrelated"))
        self.update("A", "2", "builder/A", "open", "Needs rework")
        self.assertFalse(self.wakes("--status"))
        self.update("C", "2", "builder/C", "working", "Late wake", success=False)
        self.update("A", "3", "builder/D", "working", "Repair")
        again, = self.wakes("A", "4", "builder/D", "done", "Repaired")
        self.assertNotEqual(wake["clientRequestId"], again["clientRequestId"])
        self.update("C", "2", "builder/C", "working", "Resuming")
        self.assertFalse(self.wakes("--status"))

    def test_legacy_board_immediate_wake_and_no_dependency_cycles(self):
        self.directory.mkdir(parents=True)
        self.board.write_text("# Ticket work\n\n| Task | Revision | Owner | State | Scope, dependency or handoff |\n"
                              "| --- | --- | --- | --- | --- |\n| A | 1 | planner | working | Prior |\n")
        self.update("B", "0", "planner/edge", "working", "Look up details")
        self.update("A", "1", "planner", "waiting", "Await helper", "--after", "B")
        before = self.board.read_bytes()
        for invalid in ("A", "B", "missing"):
            self.update("B", "1", "planner/edge", "waiting", "Blocked", "--after", invalid, success=False)
        self.update("B", "1", "planner/edge", "done", "Invalid", "--after", "A", success=False)
        self.assertEqual(self.board.read_bytes(), before)
        self.update("B", "1", "planner/edge", "done", "Ready")
        self.update("A", "2", "planner", "working", "Resume")
        wake, = self.wakes("A", "3", "planner", "waiting", "Already ready", "--after", "B")
        self.assertEqual(wake["revision"], 4)

    def test_retirement_releases_only_the_confirmed_claims_and_keeps_work(self):
        for task in ("A", "B", "C"):
            self.update(task, "0", "builder/db", "working", "Investigate")
        self.update("D", "0", "builder/api", "working", "Agree on contract")
        self.update("B", "1", "builder/db", "waiting", "Need contract", "--after", "D")
        self.update("C", "1", "builder/db", "done", "Shipped findings")
        self.update("--post", "N", "builder/db", "finding", "Both columns nullable")
        before = self.board.read_bytes()
        for claims in (["A=1"], ["A=1", "B=1"], ["A=1", "B=2", "D=1"]):
            self.update("--retire", "builder/db", *claims, success=False)
        self.assertEqual(self.board.read_bytes(), before)
        self.update("--retire", "builder/db", "B=2", "A=1")
        rows = self.board.read_text()
        self.assertIn("| A | 2 | - | open |", rows)
        self.assertIn("| B | 3 | - | open |", rows)
        self.assertIn("Need contract", rows)
        self.assertIn("| C | 2 | builder/db | done | Shipped findings", rows)
        self.assertIn("| D | 1 | builder/api | working |", rows)
        self.assertIn("Both columns nullable", self.update("--search"))
        self.update("B", "3", "builder/new", "working", "Take over")
        self.update("B", "4", "builder/new", "working", "Too early", success=False)
        wake, = self.wakes("D", "1", "builder/api", "done", "Interface ready")
        self.assertEqual(wake["owner"], "builder/new")

    def test_capacity_is_checked_atomically_and_counts_working_owners(self):
        jobs = [self.start(str(i), "0", f"builder/{i}", "working", "Investigate", "--limit", "1")
                for i in range(3)]
        for job in jobs:
            job.communicate(timeout=10)
        winner, = [str(i) for i, job in enumerate(jobs) if job.returncode == 0]
        owner = "builder/" + winner
        self.update("local", "0", owner, "working", "Same person", "--limit", "1")
        self.update(winner, "1", owner, "waiting", "Wait")
        self.update("new", "0", "builder/new", "working", "No slot", "--limit", "1", success=False)
        self.update("local", "1", owner, "done", "Finished")
        self.update("new", "0", "builder/new", "working", "Slot free", "--limit", "1")
        self.update(winner, "2", owner, "working", "Resume", "--limit", "1", success=False)
        self.update(winner, "2", owner, "working", "Resume", "--limit", "2")
        self.assertIn("Working owners (2)", self.update("--status"))

    def test_queue_at_capacity_and_preserve_dependencies_during_note_changes(self):
        self.update("C", "0", "builder/test", "working", "Build", "--limit", "1")
        self.update("--queue", "fixture", "Prepare data")
        self.update("--queue", "C", "Cannot overwrite", success=False)
        self.update("--queue", "fixture", "Cannot duplicate", success=False)
        self.assertIn("| fixture | 1 | - | open | Prepare data", self.update("--status"))
        self.update("C", "1", "builder/test", "waiting", "Need fixtures", "--after", "fixture")
        self.update("C", "2", "builder/test", "waiting", "Need fixtures for retry")
        self.update("C", "3", "builder/test", "working", "Too soon", success=False)
        self.update("fixture", "1", "builder/data", "working", "Prepare", "--limit", "1")
        event, = self.wakes("fixture", "2", "builder/data", "done", "Prepared")
        self.assertEqual((event["task"], event["revision"]), ("C", 3))
