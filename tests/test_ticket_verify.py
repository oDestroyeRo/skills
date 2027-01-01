from concurrent.futures import ThreadPoolExecutor
from functools import partial
import json
import os
from pathlib import Path
import subprocess
import sys

from test_ticket_work import ISSUE, SCRIPT, TicketFixture


VERIFY = SCRIPT.with_name("verify.py")
WRITER = ("--changed-by", "build", "codex", "gpt-6", "gpt")
INDEPENDENT = ("--verify-with", "review", "claude-code", "claude-opus-5", "claude")
HEADER = ("| ID | Kind | What must be true | Implementation evidence | Independent result |\n"
          "| --- | --- | --- | --- | --- |\n")
PASS = '<testsuite tests="1"><testcase name="fixture"/></testsuite>'


class VerificationTest(TicketFixture):
    def setUp(self):
        super().setUp()
        self.repo = Path(self.env["HOME"]) / "fixture"
        self.repo.mkdir()
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                        GIT_SSH_VARIANT="ssh", GIT_SSH_COMMAND="sh -c 'exec git-upload-pack .'")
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
        self.verify("candidate", self.sha, *WRITER, *INDEPENDENT)

    def git(self, *args):
        return subprocess.check_output(["git", *args], cwd=self.repo, env=self.env, text=True).strip()

    def verify(self, *args, success=True, pr=None, ticket=ISSUE, cwd=None, env=None):
        proc = subprocess.run([sys.executable, str(VERIFY), ticket, *args], cwd=cwd or self.repo,
                              env=env or self.env, input=json.dumps(pr) if pr is not None else None,
                              capture_output=True, text=True, timeout=20)
        self.assertEqual(proc.returncode == 0, success, proc.stdout + proc.stderr)
        return proc.stdout if success else proc.stderr

    def write_checks(self, implementation="", independent="", *, table=None):
        (table or self.table).write_text(
            HEADER + f"| C1 | test | reads the commit | {implementation} | {independent} |\n"
            + f"| C2 | command | clean build | {implementation} | {independent} |\n\n## Talk\n")

    def execute(self, thread, snippet="", report=PASS, success=True):
        code = ("from pathlib import Path; import os; "
                "assert Path('value').read_text() == 'committed'; "
                "assert not Path('cache').exists(); "
                "assert not Path('local').exists(); " + snippet)
        if report is not None:
            code += f"Path(os.environ['DSTACK_JUNIT']).write_text({report!r})"
        out = self.verify("run", self.sha, thread, "C1,C2", "--", sys.executable, "-c", code,
                          success=success)
        return out.split()[-1] if success else out

    def record(self):
        implementation = self.execute("build")
        self.write_checks(f"{self.sha} {implementation} ran fixture")
        receipt = self.execute("review")
        self.submit({"C1": f"PASS {receipt} read value", "C2": f"PASS {receipt} build"})

    def submit(self, findings, thread="review", success=True, revision=None):
        revision = revision or json.loads(self.verify("brief", self.sha))["review_revision"]
        return self.verify("submit", self.sha, thread, revision, pr=findings, success=success)

    def start_branch(self):
        self.git("branch", "-M", "main")
        self.git("remote", "add", "origin", "git@github.com:team/demo.git")
        self.base = self.sha
        self.git("checkout", "-qb", "feature")

    def prepare_merge(self, *options):
        self.start_branch()
        self.git("commit", "-qm", "implementation", "--allow-empty")
        self.sha = self.git("rev-parse", "HEAD")
        self.verify(*self.plan, "--delivery", "merge", *options)
        self.verify("candidate", self.sha, "--base-sha", self.base, *WRITER, *INDEPENDENT)
        self.record()

    def request(self):
        return dict(repository="team/demo", url="https://github.com/team/demo/pull/2", number=2,
                    headSha=self.sha, baseBranch="main", isDraft=False, state="open", mergeability="mergeable",
                    unresolvedThreads=0, checks=dict(passed=2, pending=0, failed=[]),
                    checkRuns=[dict(name="unit", status="success"), dict(name="build", status="success")])

    def commit_file(self, name):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("changed")
        self.git("add", "--", name)
        self.git("commit", "-qm", "change " + name)
        return self.git("rev-parse", "HEAD")

    def scoped_ticket(self):
        self.start_branch()
        self.sha = self.commit_file("src/retry.py")
        self.plan += ("--delivery", "merge")
        self.verify(*self.plan, "--related", "src", "--related", "value")
        self.verify("candidate", self.sha, "--base-sha", self.base, *WRITER, *INDEPENDENT)
        self.record()

    def advance_main(self, name):
        self.git("checkout", "-q", "main")
        tip = self.commit_file(name)
        self.git("checkout", "-q", "feature")
        return tip

    def test_unrelated_target_advance_keeps_checks_and_verifies_the_combined_squash(self):
        self.scoped_ticket()
        original = self.table.read_bytes()
        tip = self.advance_main("src-other/notes.txt")
        pr = dict(self.request(), behindBy=1, baseSha=tip)
        self.verify("gate", self.sha, "--publish")
        target = self.verify("gate", self.sha, "--number", "2", "--authorize", pr=pr)
        self.assertEqual(json.loads(target)["expectedHeadSha"], self.sha)
        self.assertEqual(self.table.read_bytes(), original)
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--squash", "feature")
        self.git("commit", "-qm", "squash")
        landed = self.git("rev-parse", "HEAD")
        self.verify("merged", self.sha, "--number", "2", "--commit", landed, pr={**pr, "state": "merged"})
        self.verify("gate", self.sha, "--post")

    def test_required_branch_update_reuses_original_receipts_but_not_merge_permission(self):
        self.scoped_ticket()
        old, table = self.sha, self.table.read_text()
        self.verify("gate", old, "--number", "2", "--authorize", pr=self.request())
        tip = self.advance_main("docs/guide.md")
        self.git("rebase", "-q", "main")
        self.sha = self.git("rev-parse", "HEAD")
        self.verify("candidate", self.sha, "--base-sha", tip, *WRITER, *INDEPENDENT)
        self.verify("gate", self.sha, "--publish")
        self.assertEqual(self.table.read_text(), table)
        self.table.write_text(table.replace(old, self.sha))
        self.verify("gate", self.sha, success=False)
        self.table.write_text(table)
        pr = self.request()
        error = self.verify("merged", self.sha, "--number", "2", "--commit", self.sha,
                            pr={**pr, "state": "merged"}, success=False)
        self.assertIn("Unconfirmed merge", error)
        self.verify("gate", self.sha, "--number", "2", pr={**pr, "headSha": old}, success=False)
        self.verify("gate", self.sha, "--number", "2", "--authorize", pr=pr)
        self.execute("review", "raise SystemExit(7); ", success=False)
        self.verify("gate", self.sha, success=False)

    def test_related_target_changes_invalidate_checks_before_and_after_integration(self):
        self.scoped_ticket()
        for path in (".github/workflows/test.yml", "package-lock.json", "value", "src/new dependency.py"):
            with self.subTest(path=path):
                self.git("branch", "-f", "main", self.base)
                tip = self.advance_main(path)
                self.verify("gate", self.sha, "--publish", success=False)
                self.verify("gate", self.sha, "--number", "2", pr=self.request(), success=False)
        self.git("merge", "-q", "--no-edit", "main")
        self.sha = self.git("rev-parse", "HEAD")
        self.verify("candidate", self.sha, "--base-sha", tip, *WRITER, *INDEPENDENT)
        self.verify("gate", self.sha, success=False)
        self.record()
        self.verify("gate", self.sha, "--publish")

    def test_scope_covers_rename_source_and_cannot_exclude_ticket_files(self):
        self.scoped_ticket()
        self.git("checkout", "-q", "main")
        self.git("mv", "value", "notes")
        self.git("commit", "-qm", "move dependency")
        self.git("checkout", "-q", "feature")
        self.verify("gate", self.sha, "--publish", success=False)
        self.git("branch", "-f", "main", self.base)
        self.verify(*self.plan, "--related", "value")
        self.verify("candidate", self.sha, "--base-sha", self.base, *WRITER, *INDEPENDENT)
        self.verify("gate", self.sha, success=False)
        self.record()
        self.advance_main("src/retry.py")
        self.verify("gate", self.sha, "--publish", success=False)

    def test_unscoped_or_unknown_inputs_cannot_skip_verification(self):
        self.prepare_merge()
        for name in ("", "../src", "./src", "src//lib", "/abs", "src/*.py", ":(exclude)src"):
            self.verify(*self.plan, "--delivery", "merge", "--related", name, success=False)
        self.advance_main("docs/readme")
        self.verify("gate", self.sha, "--publish", success=False)
        self.git("branch", "-f", "main", self.base)
        self.verify(*self.plan, "--delivery", "merge", "--related", "misspelled-input")
        self.verify("candidate", self.sha, "--base-sha", self.base, *WRITER, *INDEPENDENT)
        self.record()
        self.advance_main("docs/another")
        self.verify("gate", self.sha, "--publish", success=False)

    def test_integration_with_an_extra_edit_requires_fresh_checks(self):
        self.scoped_ticket()
        tip = self.advance_main("docs/faq.md")
        self.git("merge", "-q", "--no-edit", "main")
        self.sha = self.commit_file("unreviewed")
        self.verify("candidate", self.sha, "--base-sha", tip, *WRITER, *INDEPENDENT)
        self.verify("gate", self.sha, success=False)

    def test_scoped_advance_requires_current_ci_and_exact_authorized_tree(self):
        self.scoped_ticket()
        tip = self.advance_main("docs/guide")
        pr = dict(self.request(), behindBy=1, baseSha=tip)
        live = ("gate", self.sha, "--number", "2", "--authorize")
        for changes in (dict(behindBy=0), dict(baseSha=self.base), dict(mergeability="conflicting"),
                        dict(unresolvedThreads=1), dict(checks={**pr["checks"], "pending": 1})):
            self.verify(*live, pr={**pr, **changes}, success=False)
        self.verify(*live, pr=pr)
        self.git("checkout", "-q", "main")
        self.git("merge", "-q", "--squash", "feature")
        landed = self.commit_file("extra")
        error = self.verify("merged", self.sha, "--number", "2", "--commit", landed,
                            pr={**pr, "state": "merged", "mergeCommitSha": landed}, success=False)
        self.assertIn("Merged tree differs", error)

    def test_multiple_advances_use_the_full_range_and_require_the_original_roster(self):
        self.scoped_ticket()
        self.advance_main("docs/one")
        self.verify("gate", self.sha, "--publish")
        tip = self.advance_main("examples/two")
        self.verify("gate", self.sha, "--number", "2", pr=dict(self.request(), behindBy=2))
        self.git("merge", "-q", "--no-edit", "main")
        self.sha = self.git("rev-parse", "HEAD")
        self.verify("candidate", self.sha, "--base-sha", tip, *WRITER,
                    "--verify-with", "other", "provider", "gemini-4", "gemini")
        self.verify("gate", self.sha, success=False)

    def test_failed_evidence_cannot_be_reused_after_an_unrelated_update(self):
        self.scoped_ticket()
        self.execute("review", "raise SystemExit(1); ", success=False)
        tip = self.advance_main("docs/notes")
        self.git("merge", "-q", "--no-edit", "main")
        self.sha = self.git("rev-parse", "HEAD")
        self.verify("candidate", self.sha, "--base-sha", tip, *WRITER, *INDEPENDENT)
        self.verify("gate", self.sha, success=False)

    def test_new_target_objects_must_be_fetched_before_reuse(self):
        self.scoped_ticket()
        remote = self.repo.parent / "upstream"
        self.git("clone", "-q", "-b", "main", str(self.repo), str(remote))
        for key in ("user.email", "user.name"):
            self.git("-C", str(remote), "config", key, self.git("config", key))
        (remote / "notes").touch()
        self.git("-C", str(remote), "add", "notes")
        self.git("-C", str(remote), "commit", "-qm", "advance remote")
        self.env.update(UPSTREAM=str(remote), GIT_SSH_COMMAND="sh -c 'exec git-upload-pack \"$UPSTREAM\"'")
        self.assertIn("Fetch the live target", self.verify("gate", self.sha, "--publish", success=False))
        self.git("fetch", "-q", "origin", "main")
        self.verify("gate", self.sha, "--publish")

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
        self.execute("review", "raise SystemExit(7); ", success=False)
        self.verify("gate", self.sha, success=False)

    def test_dirty_runner_and_missing_failed_empty_or_skipped_reports_block(self):
        self.execute("review", "Path('value').write_text('modified'); ", success=False)
        for report in (None, "not XML", "<testsuite/>", '<testsuite tests="2"><testcase/></testsuite>',
                       '<testsuite failures="1"><testcase/></testsuite>',
                       "<testsuite><testcase><skipped/></testcase></testsuite>",
                       "<testsuite><testcase><error/></testcase></testsuite>"):
            with self.subTest(report=report):
                self.execute("review", report=report, success=False)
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
        self.verify("candidate", sha, *WRITER, *INDEPENDENT)
        self.verify("gate", sha, success=False)

    def test_every_writer_and_reviewer_counts_across_providers_and_failover(self):
        helper = ("--changed-by", "helper", "proxy", "pool/claude-sonnet-5", "sonnet")
        self.verify("candidate", self.sha, *WRITER, *helper, *INDEPENDENT, success=False)
        self.verify("candidate", self.sha, *WRITER, *INDEPENDENT, success=False)
        self.verify("candidate", self.sha, *WRITER, *INDEPENDENT,
                    "--verify-with", "alt", "proxy", "gpt-5", "other", success=False)
        self.verify("candidate", self.sha, *WRITER, *INDEPENDENT, *helper,
                    "--same-family-reason", "explicit user override")
        self.verify("candidate", self.sha, *WRITER, "--verify-with", "build", "alt", "gemini-4", "gemini",
                    success=False)
        self.verify("candidate", self.sha, *WRITER, "--verify-with", "other", "alt", "pool/gpt-6", "gpt",
                    "--same-family-reason", "unavailable", success=False)
        self.verify("run", self.sha, "stranger", "C1", "--", "true", success=False)

    def test_unverified_policy_blocks_merge_even_with_passing_host_results(self):
        self.update("--release")
        self.env["DSTACK_ATTEMPT"] = json.loads(self.update("--start", "--limit", "2"))["run"]["attempt"]
        self.verify("gate", self.sha, success=False)
        self.verify("plan", "--base", "main")
        self.verify("candidate", self.sha, *WRITER, *INDEPENDENT)
        self.record()
        self.verify("gate", self.sha)
        pr = dict(repository="team/demo", url="https://github.com/team/demo/pull/2", number=2,
                  headSha=self.sha, baseBranch="main", isDraft=False, state="open", mergeability="mergeable",
                  unresolvedThreads=0, checks=dict(passed=1, pending=0, failed=[]),
                  checkRuns=[dict(name="unit", status="success", required=True)])
        error = self.verify("gate", self.sha, "--number", "2", pr=pr, success=False)
        self.assertIn("Missing repository CI policy", error)

    def test_live_ci_requires_current_complete_unique_checks_and_resolved_review(self):
        self.prepare_merge()
        pr = self.request()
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

    def test_identical_replays_and_rejected_reviewer_preserve_every_receipt(self):
        self.record()
        path = self.directory / "PROOF.json"
        original = path.read_bytes()
        self.verify("plan", "--base", "main", "--policy", "protected branch",
                    "--required", "build", "--required", "unit")
        self.verify("candidate", self.sha, *WRITER, *INDEPENDENT)
        self.verify("candidate", self.sha, *WRITER, "--verify-with", *WRITER[1:], success=False)
        self.assertEqual(original, path.read_bytes())
        self.assertFalse((self.directory / "history").exists())
        self.verify("gate", self.sha)
        self.verify("candidate", self.sha, *WRITER, "--verify-with", "new", "other", "gemini-4", "gemini")
        self.verify("gate", self.sha, success=False)
        self.assertEqual(json.loads(path.read_bytes())["results"], {})
        snapshot, = (self.directory / "history").glob("*/PROOF.json")
        self.assertEqual(snapshot.read_bytes(), original)
        self.assertEqual(snapshot.with_name("CHECKS.md").read_bytes(), self.table.read_bytes())

    def test_new_sha_plan_or_attempt_archives_evidence_and_requires_fresh_runs(self):
        self.record()
        self.git("commit", "-qm", "rebase", "--allow-empty")
        sha = self.git("rev-parse", "HEAD")
        self.verify("candidate", sha, *WRITER, *INDEPENDENT)
        self.verify("gate", sha, success=False)
        self.sha = sha
        self.record()
        self.verify(*self.plan, "--required", "security")
        self.verify("gate", sha, success=False)
        self.verify("candidate", sha, *WRITER, *INDEPENDENT)
        self.record()
        self.update("--release")
        self.env["DSTACK_ATTEMPT"] = json.loads(self.update("--start", "--limit", "3"))["run"]["attempt"]
        self.verify(*self.plan)
        self.verify("candidate", sha, *WRITER, *INDEPENDENT)
        self.verify("gate", sha, success=False)
        self.assertEqual(len(list((self.directory / "history").glob("*/PROOF.json"))), 3)

    def test_blind_inputs_submission_and_new_verdict(self):
        receipt = self.execute("build")
        self.write_checks(f"{self.sha} {receipt} implementation-secret", "FAIL previous-decision")
        with self.table.open("a") as stream:
            stream.write("Private discussion\n")
        clean = self.verify("brief", self.sha)
        self.assertIn("reads the commit", clean)
        for value in (receipt, "implementation-secret", "previous-decision", "Private discussion"):
            self.assertNotIn(value, clean)
        self.submit({"C1": "PASS stale secret", "C2": "PASS stale build"}, success=False)
        receipt = self.execute("review")
        findings = {"C1": f"PASS {receipt} independent | observation", "C2": f"PASS {receipt} compiled"}
        self.submit(findings, thread="build", success=False)
        self.submit({"C1": "FAIL missing"}, success=False)
        self.submit({**findings, "C2": "QUESTION clarify"})
        self.verify("gate", self.sha, success=False)
        self.submit(findings, revision=json.loads(clean)["review_revision"], success=False)
        self.submit(findings)
        self.verify("gate", self.sha)
        self.assertIn("independent &#124; observation", self.table.read_text())
        self.assertIn("Private discussion", self.table.read_text())
        self.assertEqual(len(json.loads((self.directory / "PROOF.json").read_text())["submissions"]), 2)
        self.table.write_text(self.table.read_text().replace("PASS ", "PASS edited "))
        self.verify("gate", self.sha, success=False)

    def test_delayed_pass_cannot_bind_to_a_new_execution(self):
        old = self.execute("review")
        self.execute("review")
        self.submit({key: f"PASS {old} stale" for key in ("C1", "C2")}, success=False)

    def test_incorrect_target_repository_and_old_base_are_rejected(self):
        self.prepare_merge()
        pr = self.request()
        self.git("remote", "set-url", "origin", "git@github.com:fork/demo.git")
        self.verify("gate", self.sha, "--number", "2", "--authorize", pr=pr, success=False)
        self.git("remote", "set-url", "origin", "ssh://git@github.com/team/demo.git")
        self.verify("gate", self.sha, "--number", "2", "--authorize", pr=pr)
        self.git("branch", "-f", "main", self.sha)
        self.verify("merged", self.sha, "--commit", self.base, "--number", "2",
                    pr={**pr, "state": "merged"}, success=False)

    def test_disclosed_writer_blocks_old_proof_even_after_invalid_reviewer(self):
        self.record()
        old = (self.directory / "PROOF.json").read_bytes()
        self.verify("candidate", self.sha, *WRITER, "--changed-by", "two", "proxy", "claude-sonnet", "x",
                    *INDEPENDENT, success=False)
        self.assertEqual((self.directory / "PROOF.json").read_bytes(), old)
        self.verify("gate", self.sha, success=False)
        self.verify("candidate", self.sha, *WRITER, *INDEPENDENT, success=False)

    def test_behind_or_moved_or_unreadable_base_refused_without_a_queue(self):
        self.prepare_merge()
        self.verify("gate", self.sha, "--publish")
        live = ("gate", self.sha, "--number", "2")
        pr = self.request()
        for change in (dict(behindBy=2), dict(mergeability="conflicting")):
            error = self.verify(*live, pr={**pr, **change}, success=False)
            self.assertIn("resolve conflicts", error)
        for change in (dict(behindBy="0"), dict(baseSha=self.sha)):
            self.verify(*live, pr={**pr, **change}, success=False)
        self.verify(*live, pr={**pr, "behindBy": None})
        self.git("branch", "-f", "main", self.sha)
        self.verify("candidate", self.sha, "--base-sha", self.base, *WRITER, *INDEPENDENT, success=False)
        self.verify(*live, pr={**pr, "behindBy": 0}, success=False)
        self.verify("gate", self.sha, "--publish", success=False)
        self.git("branch", "-D", "main")
        self.verify(*live, pr=pr, success=False)
        self.verify("gate", self.sha)

    def test_parallel_tickets_on_one_target_and_reverification_after_a_conflict(self):
        self.start_branch()
        other = ISSUE[:-1] + "2"
        claim = json.loads(self.update("--start", "--limit", "2", ticket=other))
        checkout = self.repo.parent / "other"
        self.git("worktree", "add", "-q", "-b", "other", str(checkout), self.base)
        verify_other = partial(self.verify, ticket=other, cwd=checkout,
                               env=dict(self.env, DSTACK_ATTEMPT=claim["run"]["attempt"]))
        for tree in (self.repo, checkout):
            (tree / "features").write_text(tree.name + "\n")
            self.git("-C", str(tree), "add", "features")
            self.git("-C", str(tree), "commit", "-qm", tree.name)

        def ready(verify, table, sha, number, expected):
            def run(thread):
                code = ("from pathlib import Path; "
                        f"assert Path('features').read_text().splitlines() == {expected!r}; "
                        f"Path('{{junit}}').write_text({PASS!r})")
                return verify("run", sha, thread, "C1,C2", "--", sys.executable, "-c", code).split()[-1]

            self.write_checks(table=table)
            verify(*self.plan, "--delivery", "merge")
            verify("candidate", sha, "--base-sha", self.base, *WRITER, *INDEPENDENT)
            self.write_checks(f"{sha} {run('build')} enabled", table=table)
            revision = json.loads(verify("brief", sha))["review_revision"]
            receipt = run("review")
            verify("submit", sha, "review", revision, pr={key: f"PASS {receipt} present" for key in ("C1", "C2")})
            verify("gate", sha, "--publish")
            pr = dict(self.request(), number=number, headSha=sha, url=f"https://github.com/team/demo/pull/{number}")
            verify("gate", sha, "--number", str(number), "--authorize", pr=pr)
            return pr

        self.sha = self.git("rev-parse", "HEAD")
        landed = self.git("rev-parse", "other")
        with ThreadPoolExecutor(2) as pool:
            first = pool.submit(ready, verify_other, Path(claim["directory"]) / "CHECKS.md", landed, 3, ["other"])
            second = pool.submit(ready, self.verify, self.table, self.sha, 2, [self.repo.name])
            winner, stale = first.result(), second.result()

        self.git("branch", "-f", "main", landed)
        verify_other("merged", landed, "--number", "3", "--commit", landed, pr={**winner, "state": "merged"})
        self.verify("gate", self.sha, "--publish", success=False)
        self.verify("gate", self.sha, "--number", "2", "--authorize", pr=stale, success=False)

        with self.assertRaises(subprocess.CalledProcessError):
            self.git("merge", "--no-edit", "main")
        self.assertEqual(self.git("diff", "--name-only", "--diff-filter=U"), "features")
        (self.repo / "features").write_text("other\n" + self.repo.name + "\n")
        self.git("commit", "-qam", "resolve both features")
        self.sha = self.git("rev-parse", "HEAD")
        self.base = landed
        self.verify("candidate", self.sha, "--base-sha", landed, *WRITER, *INDEPENDENT)
        self.verify("gate", self.sha, "--publish", success=False)
        current = ready(self.verify, self.table, self.sha, 2, ["other", self.repo.name])
        self.verify("gate", self.sha, "--number", "2", "--authorize", pr=stale, success=False)
        self.git("branch", "-f", "main", self.sha)
        self.verify("merged", self.sha, "--number", "2", "--commit", self.sha, pr={**current, "state": "merged"})

    def test_narrow_scope_stops_delivery(self):
        self.record()
        self.verify("gate", self.sha)
        self.verify("gate", self.sha, "--publish", success=False)
        self.verify("gate", self.sha, "--number", "2", pr=self.request(), success=False)
        self.verify(*self.plan, "--delivery", "review", "--close", success=False)
        self.verify(*self.plan, "--delivery", "review")
        self.verify("candidate", self.sha, *WRITER, *INDEPENDENT, success=False)
        self.git("branch", "-M", "main")
        self.git("remote", "add", "origin", "git@github.com:team/demo.git")
        self.verify("candidate", self.sha, "--base-sha", self.sha, *WRITER, *INDEPENDENT)
        self.record()
        self.verify("gate", self.sha, "--publish")
        self.verify("gate", self.sha, "--number", "2", pr=self.request(), success=False)

    def test_separate_merge_post_merge_acceptance_and_closure(self):
        self.prepare_merge("--after-merge", "M1=main pipeline", "--accept", "A1=live acceptance", "--close")
        pr = self.request()
        merged = {**pr, "state": "merged"}
        action = ("merged", self.sha, "--commit", self.sha, "--number", "2")
        self.verify(*action, pr=merged, success=False)
        self.verify("gate", self.sha, "--number", "2", "--authorize", pr=pr)
        self.verify("gate", self.sha, "--post", success=False)
        self.verify("gate", self.sha, "--close", success=False)
        self.verify(*action, pr=merged, success=False)
        self.git("branch", "-f", "main", self.sha)
        for bad in (pr, {**merged, "headSha": "old"}, {**merged, "mergeCommitSha": "bad"}):
            self.verify(*action, pr=bad, success=False)
        self.verify(*action, pr=merged)
        self.verify("gate", self.sha, "--post", success=False)
        confirm = ("confirm", self.sha, self.sha)
        self.verify(*confirm, "acceptance", "A1", "PASS", "premature", success=False)
        self.verify(*confirm, "post", "M1", "PASS", "main pipeline 1")
        self.verify("gate", self.sha, "--post")
        self.verify(*confirm, "acceptance", "A1", "QUESTION", "pending release")
        self.verify("gate", self.sha, "--close", success=False)
        self.verify(*confirm, "acceptance", "A1", "PASS", "release 2")
        self.verify("gate", self.sha, "--close")
        self.verify(*confirm, "post", "M1", "FAIL", "new result")
        self.verify(*confirm, "post", "M1", "PASS", "recheck")
        self.verify("gate", self.sha, "--close", success=False)

    def test_merged_tree_must_match_and_closure_requires_scope(self):
        self.prepare_merge()
        self.verify("gate", self.sha, "--number", "2", "--authorize", pr=self.request())
        self.tracked.write_text("unreviewed")
        self.git("commit", "-am", "bad merge")
        head = self.git("rev-parse", "HEAD")
        self.git("branch", "-f", "main", head)
        merged = {**self.request(), "state": "merged"}
        self.verify("merged", self.sha, "--commit", head, "--number", "2", pr=merged, success=False)
        self.verify("gate", self.sha, "--post", success=False)
        self.verify("merged", self.sha, "--commit", self.sha, "--number", "2", pr=merged)
        self.verify("gate", self.sha, "--post")
        self.verify("gate", self.sha, "--close", success=False)

    def test_squash_merge_and_repeat_preserve_newer_main(self):
        self.prepare_merge()
        self.verify("gate", self.sha, "--number", "2", "--authorize", pr=self.request())
        self.git("checkout", "-q", "main")
        self.git("commit", "-qm", "squashed", "--allow-empty")
        commit = self.git("rev-parse", "HEAD")
        args = ("merged", self.sha, "--number", "2", "--commit", commit)
        pr = {**self.request(), "state": "merged"}
        self.verify(*args, pr=pr)
        self.git("commit", "-qm", "next landing", "--allow-empty")
        self.verify(*args, pr=pr)
        self.assertEqual(json.loads((self.directory / "PROOF.json").read_text())["merged"], commit)
        self.verify("gate", self.sha, "--post")

    def test_detached_verification_can_run_during_another_tickets_benchmark(self):
        other = ISSUE[:-1] + "2"
        attempt = json.loads(self.update("--start", "--limit", "1", ticket=other))["run"]["attempt"]
        cmd = [sys.executable, str(SCRIPT.with_name("resources.py")), other, "--resource", "benchmark",
               "--timeout", "12", "--", sys.executable, "-c", "print('ready', flush=True); input()"]
        with subprocess.Popen(cmd, env=dict(self.env, DSTACK_ATTEMPT=attempt), cwd=self.repo,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as bench:
            try:
                self.assertEqual(bench.stdout.readline().strip(), "ready")
                self.verify("run", self.sha, "--resource", "benchmark", "--wait", "1", "build", "C2", "--", "true")
                self.assertIsNone(bench.poll())
            finally:
                bench.communicate("stop\n", timeout=8)
        self.assertEqual(bench.returncode, 0)

    def test_detached_runner_cleanup_failure_invalidates_receipt(self):
        self.record()
        error = self.verify("run", self.sha, "--resource", "service", "--cleanup", "false",
                            "build", "C2", "--", "true", success=False)
        self.assertIn("cleanup failed", error)
        self.verify("gate", self.sha, success=False)

    def test_independent_peers_share_the_task_without_a_designated_submitter(self):
        other = ("--verify-with", "peer", "proxy", "gemini-4", "gemini")
        self.verify("candidate", self.sha, *WRITER, *INDEPENDENT, *other)
        receipt = self.execute("build")
        self.write_checks(f"{self.sha} {receipt} ran fixture")
        proof = json.loads((self.directory / "PROOF.json").read_text())
        self.assertIn("implementation/C1", proof["results"])
        self.assertNotIn("independent/C1", proof["results"])
        findings = {key: f"PASS {receipt} self review" for key in ("C1", "C2")}
        self.submit(findings, thread="review", success=False)
        independent = self.execute("peer")
        findings = {key: f"PASS {independent} checked" for key in ("C1", "C2")}
        self.submit(findings, thread="build", success=False)
        self.submit(findings, thread="other", success=False)
        self.submit(findings, thread="review")
        self.verify("candidate", self.sha, *WRITER, *other, *INDEPENDENT)
        self.verify("gate", self.sha)

    def test_failed_review_schedules_repair_then_fresh_verification(self):
        self.record()
        revision = json.loads(self.verify("brief", self.sha))["review_revision"]
        findings = {"C1": "FAIL private defect", "C2": "QUESTION private question"}
        answer = self.submit(findings, revision=revision)
        event = json.loads(answer.split("READY ")[1])
        self.assertEqual(event["task"], "resolve-" + revision)
        self.assertNotIn("private", self.board.read_text())
        self.assertIn(event["clientRequestId"], self.update("--status"))
        self.submit(findings, revision=revision, success=False)
        self.verify("gate", self.sha, success=False)
        self.update(event["task"], "1", "new", "working", "Resolve findings")
        self.git("commit", "-qm", "repair", "--allow-empty")
        self.sha = self.git("rev-parse", "HEAD")
        next_step = self.update(event["task"], "2", "new", "done", self.sha)
        review = json.loads(next_step.split("READY ")[1])
        self.assertEqual(review["task"], "recheck-" + revision)
        self.update(review["task"], "1", "another", "working", "Independently verify")
        self.verify("candidate", self.sha, *WRITER, "--changed-by", "new", "codex", "gpt-6", "gpt",
                    *INDEPENDENT)
        self.verify("gate", self.sha, success=False)
        self.record()
        self.verify("gate", self.sha)
        self.update(review["task"], "2", "another", "done", "Fresh evidence recorded")
        self.update("--release")

    def test_follow_up_write_failure_cannot_leave_a_previous_pass_valid(self):
        self.record()
        revision = json.loads(self.verify("brief", self.sha))["review_revision"]
        findings = {"C1": "FAIL newly found defect", "C2": "QUESTION clarify"}
        self.board.write_text("Preserve this existing file\n")
        error = self.submit(findings, revision=revision, success=False)
        self.assertIn("Unrecognized WORK.md", error)
        self.assertIn("FAIL newly found defect", self.table.read_text())
        self.assertEqual(self.board.read_text(), "Preserve this existing file\n")
        self.verify("gate", self.sha, success=False)
        self.board.rename(self.directory / "preserved.md")
        proof = (self.directory / "PROOF.json").read_bytes()
        self.submit({**findings, "C1": "FAIL changed"}, revision=revision, success=False)
        self.assertFalse(self.board.exists())
        restored = self.submit(findings, revision=revision)
        self.assertIn("READY ", restored)
        self.assertIn("resolve-" + revision, restored)
        self.assertIn("recheck-" + revision, self.board.read_text())
        self.assertEqual((self.directory / "PROOF.json").read_bytes(), proof)
        self.verify("gate", self.sha, success=False)
