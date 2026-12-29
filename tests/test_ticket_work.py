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

    def start(self, *args, ticket="demo-1"):
        return subprocess.Popen([sys.executable, str(SCRIPT), ticket, *args], env=self.env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def update(self, *args, success=True, **kwargs):
        process = self.start(*args, **kwargs)
        out, err = process.communicate(timeout=10)
        self.assertEqual(process.returncode == 0, success, out + err)
        return err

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
