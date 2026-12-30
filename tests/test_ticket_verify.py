import json
import os
from pathlib import Path
import subprocess
import sys

from test_ticket_work import ISSUE, SCRIPT, TicketFixture


VERIFY = SCRIPT.with_name("verify.py")
WRITER = ("--writer", "build", "codex", "gpt-6", "gpt")
CHECKER = ("--checker", "review", "claude-code", "claude-opus-5", "claude")
HEADER = ("| ID | Kind | What must be true | Builder evidence | Checker result |\n"
          "| --- | --- | --- | --- | --- |\n")
PASS = '<testsuite tests="1"><testcase name="fixture"/></testsuite>'


class VerificationTest(TicketFixture):
    def setUp(self):
        super().setUp()
        self.repo = Path(self.env["HOME"]) / "fixture"
        self.repo.mkdir()
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        self.git("init", "-q")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("config", "user.name", "Test")
        self.tracked = self.repo / "value"
        self.tracked.write_text("committed")
        (self.repo / ".gitignore").write_text("cache\n")
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")
        self.sha = self.git("rev-parse", "HEAD")
        self.table = self.directory / "CHECKS.md"
        self.write_checks()
        self.plan = ("plan", "--base", "main", "--policy", "protected branch",
                     "--required", "unit", "--required", "build")
        self.verify(*self.plan)
        self.verify("candidate", self.sha, *WRITER, *CHECKER)

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo, env=self.env, text=True).strip()

    def verify(self, *args, success=True, pr=None):
        proc = subprocess.run([sys.executable, str(VERIFY), ISSUE, *args], cwd=self.repo,
                              env=self.env, input=json.dumps(pr) if pr is not None else None,
                              capture_output=True, text=True, timeout=20)
        self.assertEqual(proc.returncode == 0, success, proc.stdout + proc.stderr)
        return proc.stdout if success else proc.stderr

    def write_checks(self, builder="", checker=""):
        self.table.write_text(HEADER + f"| C1 | test | reads the commit | {builder} | {checker} |\n"
                              + "| C2 | command | clean build | " + builder + " | " + checker + " |\n\n## Talk\n")

    def execute(self, role, snippet="", report=PASS, success=True):
        thread = "build" if role == "builder" else "review"
        code = ("from pathlib import Path; import os; "
                "assert Path('value').read_text() == 'committed'; "
                "assert not Path('cache').exists(); "
                "assert not Path('local').exists(); " + snippet)
        if report is not None:
            code += f"Path(os.environ['DSTACK_JUNIT']).write_text({report!r})"
        out = self.verify("run", self.sha, role, thread, "C1,C2", "--", sys.executable, "-c", code,
                          success=success)
        return out.split()[-1] if success else out

    def record(self):
        builder = self.execute("builder")
        checker = self.execute("checker")
        self.write_checks(f"{self.sha} {builder} ran fixture", f"PASS {self.sha} {checker} read value")

    def test_only_committed_inputs_and_real_runs_can_pass(self):
        self.write_checks(f"{self.sha} fake done", f"PASS {self.sha} fake read value")
        self.verify("gate", self.sha, success=False)
        self.tracked.write_text("dirty")
        self.git("add", "value")
        self.tracked.write_text("even dirtier")
        (self.repo / "local").touch()
        (self.repo / "cache").touch()
        self.env.update(GIT_DIR=str(self.repo / ".git"), GIT_WORK_TREE=str(self.repo))
        self.record()
        self.verify("gate", self.sha)
        self.assertEqual(self.tracked.read_text(), "even dirtier")
        self.assertEqual(self.git("show", ":value"), "dirty")
        self.assertEqual(len(self.git("worktree", "list").splitlines()), 1)
        self.execute("checker", "raise SystemExit(7); ", success=False)
        self.verify("gate", self.sha, success=False)

    def test_dirty_runner_and_missing_failed_empty_or_skipped_reports_block(self):
        self.execute("checker", "Path('value').write_text('modified'); ", success=False)
        for report in (None, "not XML", "<testsuite/>", '<testsuite tests="2"><testcase/></testsuite>',
                       '<testsuite failures="1"><testcase/></testsuite>',
                       "<testsuite><testcase><skipped/></testcase></testsuite>",
                       "<testsuite><testcase><error/></testcase></testsuite>"):
            with self.subTest(report=report):
                self.execute("checker", report=report, success=False)
        self.verify("gate", self.sha, success=False)

    def test_missing_changed_or_stale_verdict_and_plan_cannot_pass(self):
        self.record()
        original = self.table.read_text()
        for changed in (original.replace("PASS ", "QUESTION "), original.replace("PASS ", "FAIL "),
                        original.replace("PASS " + self.sha, "PASS stale"),
                        original.replace("C2", "C1"), original.replace("clean build", "easier"),
                        original.replace("test |", "command |"), HEADER):
            self.table.write_text(changed)
            self.verify("gate", self.sha, success=False)
        self.table.write_text(original)
        self.verify("plan", "--base", "main", success=False)
        self.verify("gate", self.sha)
        self.git("commit", "-qm", "different", "--allow-empty")
        self.verify("gate", self.sha, success=False)
        sha = self.git("rev-parse", "HEAD")
        self.verify("gate", sha, success=False)
        self.verify("candidate", sha, *WRITER, *CHECKER)
        self.verify("gate", sha, success=False)

    def test_every_writer_and_checker_counts_across_providers_and_failover(self):
        helper = ("--writer", "helper", "proxy", "pool/claude-sonnet-5", "sonnet")
        self.verify("candidate", self.sha, *WRITER, *helper, *CHECKER, success=False)
        self.verify("candidate", self.sha, *WRITER, *CHECKER, success=False)
        self.verify("candidate", self.sha, *WRITER, *CHECKER,
                    "--checker", "alt", "proxy", "gpt-5", "other", success=False)
        self.verify("candidate", self.sha, *WRITER, *CHECKER, *helper,
                    "--same-family-reason", "explicit user override")
        self.verify("candidate", self.sha, *WRITER, "--checker", "build", "alt", "gemini-4", "gemini",
                    success=False)
        self.verify("candidate", self.sha, *WRITER, "--checker", "other", "alt", "pool/gpt-6", "gpt",
                    "--same-family-reason", "unavailable", success=False)
        self.verify("run", self.sha, "checker", "stranger", "C1", "--", "true", success=False)

    def test_unverified_policy_blocks_merge_even_with_passing_host_results(self):
        self.update("--release", "main")
        self.env["DSTACK_ATTEMPT"] = json.loads(self.update("--claim", "next", "--limit", "2"))["run"]["attempt"]
        self.verify("gate", self.sha, success=False)
        self.verify("plan", "--base", "main")
        self.verify("candidate", self.sha, *WRITER, *CHECKER)
        self.record()
        self.verify("gate", self.sha)
        pr = dict(repository="team/demo", url="https://github.com/team/demo/pull/2", number=2,
                  headSha=self.sha, baseBranch="main", isDraft=False, state="open", mergeability="mergeable",
                  unresolvedThreads=0, checks=dict(passed=1, pending=0, failed=[]),
                  checkRuns=[dict(name="unit", status="success", required=True)])
        error = self.verify("gate", self.sha, "--number", "2", pr=pr, success=False)
        self.assertIn("Missing repository CI policy", error)

    def test_live_ci_requires_current_complete_unique_checks_and_resolved_review(self):
        self.record()
        pr = dict(repository="team/demo", url="https://github.com/team/demo/pull/2", number=2,
                  headSha=self.sha, baseBranch="main", isDraft=False, state="open", mergeability="mergeable",
                  unresolvedThreads=0, checks=dict(passed=2, pending=0, failed=[]),
                  checkRuns=[dict(name="unit", status="success"), dict(name="build", status="success")])
        args = ("gate", self.sha, "--number", "2")
        self.assertEqual(json.loads(self.verify(*args, pr=pr)),
                         dict(repository="team/demo", number=2, expectedHeadSha=self.sha))
        for change in [dict(headSha="stale"), dict(baseBranch="wrong"), dict(unresolvedThreads=1),
                       dict(unresolvedThreadsTruncated=True), dict(isDraft=True), dict(state="closed"),
                       dict(url="https://github.com/other/demo/pull/2"), dict(repository="other/demo"), dict(number=3),
                       dict(mergeability="unknown"), dict(passedAndSkippedRunsCursor="more"),
                       dict(checks={**pr["checks"], "incomplete": True}),
                       dict(checks={**pr["checks"], "failed": ["other"]}),
                       dict(checks={**pr["checks"], "pending": 1}), dict(checkRuns=None)]:
            with self.subTest(change=change):
                self.verify(*args, pr={**pr, **change}, success=False)
        for bad in [dict(name="unit"), dict(name="wrong"), dict(status="pending"), dict(status="cancelled"),
                    dict(status="neutral"), dict(status="skipped"), dict(status="failure"), dict(headSha="old"),
                    dict(placeholder=True)]:
            runs = [pr["checkRuns"][0], {**pr["checkRuns"][1], **bad}]
            self.verify(*args, pr={**pr, "checkRuns": runs}, success=False)
