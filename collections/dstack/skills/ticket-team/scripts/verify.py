"""Record and verify evidence for one ticket attempt. Run from the ticket checkout."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import uuid
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

sys.dont_write_bytecode = True
import resources
import work
from ticket import forge_ref, history_entry, locked, read_json, write_atomic


def require(condition, message):
    if not condition:
        raise ValueError(message)


def checks(path):
    require(not path.is_symlink(), "Refusing a CHECKS.md symlink")
    lines = path.read_text(encoding="utf-8").split("\n## Talk\n", 1)[0].strip().splitlines()
    header = "| ID | Kind | What must be true | Implementation evidence | Independent result |"
    require(len(lines) >= 3 and lines[0] == header and lines[1] == "| --- | --- | --- | --- | --- |",
            "Expected the CHECKS.md table and at least one check")
    rows = {}
    for line in lines[2:]:
        fields = [field.strip() for field in line.split("|")]
        require(len(fields) == 7 and not fields[0] and not fields[-1], "Malformed check row")
        key, kind, requirement, implementation, independent_result = fields[1:-1]
        require(re.fullmatch(r"[\w.-]+", key) and key not in rows and requirement
                and kind in ("test", "command", "inspect"), f"Invalid or duplicate check {key}")
        rows[key] = dict(kind=kind, requirement=requirement,
                         implementation=implementation, independent=independent_result)
    return rows


def member(values):
    thread, provider, model, family = values
    require(all(v.strip() == v and v for v in values), "Missing thread, provider, model or family")
    # Normalize familiar model aliases even when accessed through a different provider.
    model_id = model.casefold().split("/")[-1]
    for canonical, pattern in (("claude", "claude|sonnet|opus|haiku"),
                               ("gpt", "gpt|codex|o[1-9]"), ("gemini", "gemini")):
        if re.search(rf"(^|[._:-])({pattern})([._:-]|$)", model_id):
            family = canonical
            break
    return dict(thread=thread, provider=provider, model=model, family=family.casefold())


def independent(writers, reviewers, exception):
    require(writers and reviewers, "Record all contributors and independent verification participants")
    for reviewer in reviewers:
        for writer in writers:
            require(reviewer["thread"] != writer["thread"] and
                    reviewer["model"].casefold().split("/")[-1] != writer["model"].casefold().split("/")[-1],
                    "A writer's thread or model cannot check the candidate")
            require(reviewer["family"] != writer["family"] or exception.strip(),
                    "Choose a reviewer outside every writer's model family")


def git(*args, cwd=None):
    return subprocess.check_output(["git", *args], cwd=cwd, text=True).strip()


def require_head(sha):
    require(re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", sha) and git("rev-parse", "HEAD") == sha,
            "Expected the full current ticket commit SHA")


def passed_tests(report):
    require(report.is_file() and not report.is_symlink(), "Missing fresh JUnit report")
    root = ET.parse(report).getroot()
    require(root.tag in ("testsuite", "testsuites"), "Expected JUnit XML")
    for node in root.iter():
        require(node.tag not in ("failure", "error", "skipped") and
                all(int(node.get(k, "0")) == 0 for k in ("errors", "failures", "skipped")),
                "JUnit reported failures, errors or skips")
        if node.tag in ("testsuite", "testsuites") and "tests" in node.attrib:
            require(int(node.attrib["tests"]) == len(node.findall(".//testcase")), "Inconsistent JUnit counts")
    count = len(root.findall(".//testcase"))
    require(count > 0, "Empty JUnit results")
    return count


def execute(args, test):
    sha, argv = args.sha, args.command
    # A throwaway detached clone isolates ignored files and has no worktree registration to leak.
    with tempfile.TemporaryDirectory(prefix="ticket-check-") as temp:
        tree, report = Path(temp) / "tree", Path(temp) / "results.xml"
        git("clone", "--quiet", "--local", "--shared", "--no-checkout", "--",
            git("rev-parse", "--show-toplevel"), str(tree))
        git("checkout", "--quiet", "--detach", sha, cwd=tree)

        def clean():
            require(Path(git("rev-parse", "--show-toplevel", cwd=tree)).resolve() == tree.resolve() and
                    git("rev-parse", "HEAD", cwd=tree) == sha and
                    not git("status", "--porcelain", "--untracked-files=all", cwd=tree),
                    "Verification checkout changed")

        clean()
        env = dict(os.environ, DSTACK_JUNIT=str(report), PWD=str(tree))
        for key in ("DSTACK_ATTEMPT", "DSTACK_TICKET_HOST", "OLDPWD", "PYTHONPATH", "NODE_PATH", "GOWORK"):
            env.pop(key, None)
        command = [arg.replace("{junit}", str(report)) for arg in argv]
        code = resources.run_job(args, command, tree, env)
        clean()
        require(code == 0, f"Check exited with status {code}")
        return dict(sha=sha, command=argv, exit=code, passed=passed_tests(report) if test else None)


def applies_to(result, sha):
    # A reused receipt still names the commit that actually ran.
    return result.get("valid_for", result.get("sha")) == sha


def gate(proof, rows):
    require(proof.get("submissions"), "Submit independent findings first")
    verdicts = proof["submissions"][-1]["verdicts"]
    require({k: row["independent"] for k, row in rows.items()} == verdicts,
            "Independent verdicts differ from the submitted review")
    for key, row in rows.items():
        for column, roster in (("implementation", "writers"), ("independent", "reviewers")):
            result = proof["results"].get(column + "/" + key)
            require(result and applies_to(result, proof["sha"]) and result.get("exit") == 0 and
                    result.get("command") and result.get("receipt") and
                    result.get("thread") in [m["thread"] for m in proof[roster]] and
                    (row["kind"] != "test" or (result.get("passed") or 0) > 0),
                    f"Missing successful {column} execution for {key}")
            prefix = (["PASS"] if column == "independent" else []) + [result["sha"], result["receipt"]]
            fields = row[column].split()
            require(fields[:len(prefix)] == prefix and len(fields) > len(prefix),
                    f"Missing or outdated {column} verdict or evidence for {key}")


def record_execution(proof, args, result, receipt, resume):
    if any(m["thread"] == args.thread for m in proof["writers"]):
        column = "implementation"
    else:
        require(any(m["thread"] == args.thread for m in proof["reviewers"]), "Unregistered verification thread")
        column = "independent"
    ids = args.ids.split(",")
    require(set(ids) <= proof["plan"].keys() and len(set(ids)) == len(ids), "Unknown or duplicate check ID")
    # Invalidate previous passes before executing. A late completion cannot overwrite a retry.
    for key in ids:
        slot = column + "/" + key
        if result is None and not resume:
            proof.pop("authorization", None)
            proof["results"][slot] = {"running": receipt}
        else:
            require(proof["results"].get(slot) == {"running": receipt}, "Superseded execution")
            if result is not None:
                proof["results"][slot] = dict(result, receipt=receipt, thread=args.thread)


def merge_target(pr, number, run, proof):
    """Validate the complete, current T3 pull_request_read structuredContent."""
    sha = proof["sha"]
    repo, request_number = forge_ref(pr["url"], request=True)
    require(request_number == pr["number"] == number and repo == run["issue"].split("#")[0] and
            pr["repository"].casefold() in (repo, repo.split("/", 1)[1]) and
            pr["baseBranch"] == proof["base"] and pr["headSha"] == sha,
            "Wrong repository, request, base or head")
    require(pr["state"] == "open" and pr["isDraft"] is False, "Expected an open, non-draft request")
    require(pr["mergeability"] != "conflicting",
            "Integrate the live target, resolve conflicts and verify again.")
    require(pr["mergeability"] == "mergeable" and
            pr["unresolvedThreads"] == 0 and not pr.get("unresolvedThreadsTruncated"),
            "Request is not ready or review threads are unresolved or incomplete")
    summary, checks = pr["checks"], pr["checkRuns"]
    require(proof["policy"] and proof["required"], "Missing repository CI policy")
    require(not pr.get("passedAndSkippedRunsCursor") and not summary.get("incomplete") and
            summary["failed"] == [] and summary["pending"] == 0 and isinstance(checks, list),
            "Incomplete, failed or pending CI. Follow passedAndSkippedRunsCursor for all checks.")
    required = set(proof["required"]) | {check["name"] for check in checks if check.get("required")}
    for check in checks:
        name = check["name"]
        require(name and not check.get("placeholder") and
                all(check.get(k, sha) == sha for k in ("headSha", "commitSha", "sha")),
                "Missing check or wrong CI commit")
        if check["status"] != "success":
            require(check["status"] in ("neutral", "skipped") and name not in required,
                    f"CI check did not pass: {name}")
    for status, field in (("success", "passed"), ("skipped", "skipped"), ("neutral", "neutral")):
        require(sum(c["status"] == status for c in checks) == summary.get(field, 0),
                "CI summary and check runs disagree")
    for name in required:
        require(sum(c["name"] == name for c in checks) == 1, f"Missing or ambiguous required check: {name}")
    return dict(repository=pr["repository"], number=number, expectedHeadSha=sha)


def save(path, data):
    write_atomic(path, json.dumps(data, indent=2) + "\n")


def replace_round(path, previous, replacement):
    if previous:
        dest = history_entry(path.parent)
        save(dest / path.name, previous)
        for name in ("CHECKS.md", "MR.md"):
            source = path.parent / name
            if source.is_file() and not source.is_symlink():
                write_atomic(dest / name, source.read_text(encoding="utf-8"))
    save(path, replacement)


def criteria(entries):
    result = {}
    for entry in entries:
        key, _, description = entry.partition("=")
        require(re.fullmatch(r"[\w.-]+", key) and key not in result and description.strip(),
                "Expected unique ID=requirement entries")
        result[key] = description.strip()
    return result


def related_paths(paths):
    roots = set()
    for path in paths:
        path = path.removesuffix("/")
        require(all(part not in ("", ".", "..") for part in path.split("/")) and
                not any(c in path for c in "\\*?[]:\n\r") and path == path.strip(),
                "Use literal repository-relative files or directories for --related")
        roots.add(path)
    return sorted(roots)


def plan_round(path, run, rows, old, previous, args):
    required = sorted(set(args.required))
    require(bool(args.policy.strip()) == bool(required) and all(s.strip() for s in required),
            "Provide both the policy source and exact required check names, or defer merge")
    git("check-ref-format", "refs/heads/" + args.base)
    require(re.fullmatch(r"[\w][\w.-]*", args.remote), "Use a configured Git remote name")
    policy = dict(attempt=run["attempt"], repository=run["issue"].rsplit("#", 1)[0],
                  plan=rows, base=args.base, policy=args.policy,
                  required=required, related=related_paths(args.related),
                  remote=args.remote, delivery=args.delivery, close=args.close,
                  post=criteria(args.after_merge), acceptance=criteria(args.accept))
    require(not args.close or args.delivery == "merge", "Closing requires a merge assignment")
    if old:
        if all(old.get(k) == v for k, v in policy.items()):
            return
        require(not old.get("merged") and old["plan"].keys() <= rows.keys() and
                all(rows[k][0] == v[0] for k, v in old["plan"].items()) and
                set(old["required"]) <= set(required) and args.base == old["base"] and
                all(old.get(stage, {}).keys() <= policy[stage].keys() for stage in ("post", "acceptance")),
                "Cannot drop or downgrade planned checks, change the target or replan a merge")
    replace_round(path, previous, dict(policy, writers=old["writers"] if old else []))


def contributors(path, proof, new=()):
    # Writer disclosures survive even an ineligible reviewer. Otherwise a retry could
    # omit a newly disclosed contributor and allow their own family to approve it.
    registry = path.parent / "WRITERS.json"
    record = read_json(registry)
    known = list(proof["writers"])
    if record and record["attempt"] == proof["attempt"]:
        known = record["writers"]
    writers = list(known)
    for writer in proof["writers"] + list(new):
        if writer not in writers:
            writers.append(writer)
    if writers != known:
        save(registry, dict(attempt=proof["attempt"], writers=writers))
    return writers


def full_sha(sha):
    return isinstance(sha, str) and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", sha)


def contains(ancestor, commit):
    require(full_sha(ancestor) and full_sha(commit), "Expected full commit IDs")
    git("merge-base", "--is-ancestor", ancestor, commit)


def can_reuse(proof, rows, values):
    if (not proof.get("related") or proof["delivery"] == "local" or not proof.get("base_sha")
            or values["base_sha"] == proof["base_sha"] or values["sha"] == proof["sha"]
            or any(proof[k] != values[k] for k in ("writers", "reviewers", "exception"))):
        return False
    try:
        gate(proof, rows)
        return unrelated_tree(proof, values["base_sha"]) == git("rev-parse", values["sha"] + "^{tree}")
    except (ValueError, subprocess.CalledProcessError):
        # A fresh candidate is still valid, but needs both sets of checks.
        return False


def register(path, proof, rows, args):
    require(not proof.get("merged"), "This candidate has already merged")
    writers = contributors(path, proof, [member(v) for v in args.changed_by])
    reviewers = [member(v) for v in args.verify_with]
    require(len({r["thread"] for r in reviewers}) == len(reviewers), "Duplicate reviewer thread")
    independent(writers, reviewers, args.same_family_reason)
    reviewers.sort(key=lambda r: r["thread"])
    values = dict(sha=args.sha, base_sha=args.base_sha, writers=writers,
                  reviewers=reviewers, exception=args.same_family_reason)
    # Another ticket can land even when this registration is a replay.
    replay = all(proof.get(k) == v for k, v in values.items())
    if proof["delivery"] != "local":
        fresh_base({**proof, **values}, allow_advance=replay)
    elif args.base_sha:
        contains(args.base_sha, args.sha)
    if replay:
        return
    updated = {k: v for k, v in proof.items() if k not in ("submissions", "authorization")}
    updated.update(**values, results={}, round=uuid.uuid4().hex)
    if can_reuse(proof, rows, values):
        updated["results"] = {key: dict(result, valid_for=args.sha) for key, result in proof["results"].items()}
        updated["submissions"] = proof["submissions"]
    replace_round(path, proof if proof.get("sha") else None, updated)
    if updated["results"]:
        print("Reused passing checks for an unchanged ticket patch. Check CI on the new head.")


def review_revision(proof):
    return proof["round"] + "-" + str(len(proof.get("submissions", [])))


def submit(path, proof, rows, args, run):
    require(any(m["thread"] == args.thread for m in proof["reviewers"]),
            "Findings must come from a registered independent verification thread")
    require(isinstance(args.findings, dict) and args.findings.keys() == rows.keys(),
            "Submit one independent finding per requirement")
    verdicts = {}
    for key in rows:
        entry = args.findings[key]
        require(isinstance(entry, str) and len(entry.split()) >= 2 and len(entry.splitlines()) == 1,
                f"Missing verdict or finding for {key}")
        decision, finding = entry.split(maxsplit=1)
        require(decision in ("PASS", "FAIL", "QUESTION"), f"Bad verdict for {key}")
        if decision == "PASS":
            result = proof["results"].get("independent/" + key, {})
            receipt, _, finding = finding.partition(" ")
            require(applies_to(result, args.sha) and result.get("receipt") == receipt and
                    result.get("exit") == 0 and finding.strip(), f"Missing independent receipt or finding for {key}")
            decision += " " + result["sha"] + " " + receipt
        verdicts[key] = decision + " " + finding.strip().replace("|", "&#124;")
    record = dict(thread=args.thread, revision=args.revision, verdicts=verdicts)
    unresolved = any(not verdict.startswith("PASS ") for verdict in verdicts.values())
    if args.revision == review_revision(proof):
        proof.setdefault("submissions", []).append(record)
        proof.pop("authorization", None)
        save(path, proof)
    else:
        # A retry may only restore a missing handoff for the last recorded review.
        # The board rejects duplicate task IDs, including already claimed work.
        require(unresolved and proof.get("submissions", [])[-1:] == [record],
                "Stale review. Read the current brief.")
    # Independent verification never requires opening the evidence table before submission.
    if any(rows[key]["independent"] != verdict for key, verdict in verdicts.items()):
        table = path.parent / "CHECKS.md"
        lines = table.read_text(encoding="utf-8").split("\n")
        for index, key in enumerate(rows, start=2):
            lines[index] = lines[index].rsplit("|", 2)[0] + "| " + verdicts[key] + " |"
        write_atomic(table, "\n".join(lines))
    if unresolved:
        work.queue_resolution(path.parent / "WORK.md", run, args.sha, args.revision)


def remote_tip(proof):
    remote = proof["remote"]
    url = git("remote", "get-url", remote)
    # Normalize scp syntax as well as SSH and HTTPS clone URLs. Never print a URL
    # that may contain credentials on validation or transport errors.
    if "://" not in url:
        url = re.sub(r"^([^/:]+):", r"ssh://\1/", url)
    parsed = urlsplit(url)
    defaults = {"https": 443, "http": 80, "ssh": 22}
    require(parsed.scheme in defaults and parsed.hostname, "Expected a forge remote")
    host = parsed.hostname
    if parsed.port and parsed.port != defaults[parsed.scheme]:
        host += f":{parsed.port}"
    repo = parsed.path.strip("/").removesuffix(".git").casefold()
    require(f"{host}/{repo}" == proof["repository"], "Target remote belongs to another repository")
    ref = "refs/heads/" + proof["base"]
    output = subprocess.check_output(["git", "ls-remote", "--exit-code", "--refs", remote, ref],
                                     text=True, timeout=20, stderr=subprocess.DEVNULL,
                                     env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    sha, branch = output.split()
    require(full_sha(sha) and branch == ref, "Cannot verify the current target")
    return sha


def raw_diff(base, tree):
    # Full before/after object IDs and modes. Keep both sides of renames, including
    # paths with whitespace or non-UTF-8 bytes, independent of Git's diff settings.
    return subprocess.check_output([
        "git", "diff", "--raw", "-z", "--no-abbrev", "--no-renames", "--no-relative",
        "--no-ext-diff", "--no-textconv", "--ignore-submodules=none", base, tree, "--"])


def check_inputs(sha, related, changes):
    # Check the declared paths against the tested commit, never the working tree.
    inputs = b"".join(os.fsencode(f"{sha}:{path}\n") for path in related)
    types = subprocess.check_output(["git", "cat-file", "--batch-check=%(objecttype)"], input=inputs).splitlines()
    require(len(types) == len(related) and all(t in (b"blob", b"tree") for t in types),
            "Unknown verification input. Check the planned paths and verify again.")
    # Common repository-wide inputs supplement the ticket's declared dependencies.
    roots = {path.casefold() for path in related}
    roots.update({".github", ".gitlab", ".gitlab-ci.yml", ".circleci", ".gitattributes", ".gitmodules",
                  "codeowners", "jenkinsfile", "makefile", "dockerfile", "package.json", "package-lock.json",
                  "pnpm-lock.yaml", "pnpm-workspace.yaml", "pyproject.toml", "requirements.txt", "go.mod",
                  "go.sum", "go.work", "go.work.sum", "cargo.toml", "pom.xml", "build.gradle", "tsconfig.json"})
    for raw in changes.split(b"\0")[1::2]:
        name = os.fsdecode(raw).casefold()
        if name.endswith((".lock", ".lockb")) or any(
                name == root or name.startswith(root + "/") or root.startswith(name + "/") for root in roots):
            raise ValueError(f"Related target change in {os.fsdecode(raw)!r}. Integrate and verify again.")


def unrelated_tree(proof, tip):
    """Prove the tested patch applies unchanged outside the frozen check inputs."""
    base, sha = proof["base_sha"], proof["sha"]
    require(proof.get("related"), "Target changed without a bounded verification scope. Integrate and verify again.")
    require(git("merge-base", "--all", tip, sha) == base,
            "Target history changed. Reconcile the branch and verify again.")
    check_inputs(sha, proof["related"], raw_diff(base, tip))
    try:
        tree = git("merge-tree", "--write-tree", tip, sha)
    except subprocess.CalledProcessError as error:
        raise ValueError("Cannot predict a clean merge. Integrate the target and verify again.") from error
    # Even an incomplete declaration cannot exclude any file in the ticket patch.
    require(full_sha(tree) and raw_diff(base, sha) == raw_diff(tip, tree),
            "The target changes the ticket's patch. Integrate and verify again.")
    return tree


def fresh_base(proof, pr=None, *, allow_advance=False):
    base = proof["base_sha"]
    require(full_sha(base), "Register the full target SHA before publication.")
    tip = remote_tip(proof)
    contains(base, proof["sha"])
    if tip != base:
        require(allow_advance, "Register against the current target.")
        available = subprocess.run(["git", "cat-file", "-e", tip + "^{commit}"], stderr=subprocess.DEVNULL)
        require(available.returncode == 0,
                "Fetch the live target and repeat the gate before deciding which checks to rerun.")
    if pr is not None:
        for name in ("baseSha", "baseCommitSha"):
            require(pr.get(name, tip) == tip, "Forge and live target differ")
        behind = pr.get("behindBy")
        if behind is not None:
            require(type(behind) is int and behind >= 0, "Invalid target distance")
            distance = 0 if tip == base else int(git("rev-list", "--count", proof["sha"] + ".." + tip))
            require(behind == distance, "Target distance changed. Refresh the request and resolve conflicts.")
    if tip == base:
        return tip, git("rev-parse", proof["sha"] + "^{tree}")
    tree = unrelated_tree(proof, tip)
    require(remote_tip(proof) == tip, "Target moved during the merge check. Fetch and repeat the gate.")
    return tip, tree


def merged(path, proof, run, args):
    pr = args.pr
    repo, number = forge_ref(pr["url"], request=True)
    authorization = proof.get("authorization", {})
    require(authorization.get("number") == args.number and authorization.get("sha") == args.sha and
            repo == run["issue"].rsplit("#", 1)[0] and number == args.number == pr["number"] and
            pr["state"] == "merged" and pr["baseBranch"] == proof["base"] and pr["headSha"] == args.sha and
            pr["repository"].casefold() in (repo, repo.split("/", 1)[1]),
            "Unconfirmed merge or wrong request")
    tip = remote_tip(proof)
    contains(args.commit, tip)
    base = authorization["base_sha"]
    contains(base, args.commit)
    require(args.commit != base, "The old base cannot be the merge")
    if pr.get("mergeCommitSha"):
        require(pr["mergeCommitSha"] == args.commit, "Wrong merge commit")
    else:
        # T3 may omit the merge SHA. Verify the reviewed head itself landed or
        # identify its squash/merge directly on the verified target lineage.
        landed = git("rev-list", "--first-parent", base + ".." + tip).splitlines()
        require(args.commit in landed and (args.commit == args.sha or
                git("rev-parse", args.commit + "^1") == base),
                "Fetch target history and confirm the exact merge commit")
    require(authorization["tree"] == git("rev-parse", args.commit + "^{tree}"),
            "Merged tree differs from reviewed code")
    require(proof.get("merged", args.commit) == args.commit, "Different merge already recorded")
    if not proof.get("merged"):
        proof.update(merged=args.commit, evidence={"post": {}, "acceptance": {}})
        save(path, proof)


def post_gate(proof, close=False):
    require(proof.get("merged"), "Verify the merged commit first")
    if close:
        require(proof["close"], "Issue closure is outside the assigned scope")
    for stage in (("post", "acceptance") if close else ("post",)):
        for key in proof[stage]:
            require(proof["evidence"][stage].get(key, {}).get("result") == "PASS",
                    f"Outstanding {stage} criterion {key}")


def confirm(path, proof, args):
    require(proof.get("merged") == args.commit and args.key in proof[args.stage] and args.note.strip(),
            "Expected the verified merge commit, a planned criterion and supporting evidence")
    if args.stage == "acceptance":
        post_gate(proof)
    elif args.result != "PASS":
        proof["evidence"]["acceptance"].clear()
    proof["evidence"][args.stage][args.key] = dict(result=args.result, note=args.note)
    save(path, proof)


def update(args, result=None, receipt=None, resume=False):
    with locked(args.ticket) as (directory, run):
        path = directory / "PROOF.json"
        previous = read_json(path)
        proof = previous if previous and previous["attempt"] == run["attempt"] else None
        rows = checks(directory / "CHECKS.md")
        plan = {key: [row["kind"], row["requirement"]] for key, row in rows.items()}
        if args.action == "plan":
            plan_round(path, run, plan, proof, previous, args)
            return
        require(proof and proof["plan"] == plan and "delivery" in proof,
                "Missing, legacy or changed plan. Reconcile CHECKS.md first.")
        after = args.action in ("confirm", "merged") or (args.action == "gate" and (args.close or args.post))
        if not after:
            require(not proof.get("merged"), "Candidate already merged. Use the post-merge gates.")
            require_head(args.sha)
        if args.action == "candidate":
            register(path, proof, rows, args)
            return
        require(proof.get("sha") == args.sha, "Record the current candidate and roster first")
        require(contributors(path, proof) == proof["writers"], "Register all disclosed writers first")
        independent(proof["writers"], proof["reviewers"], proof["exception"])
        if args.action == "brief":
            print(json.dumps(dict(sha=args.sha, base=proof["base"], base_sha=proof["base_sha"],
                                  related=proof.get("related", []),
                                  review_revision=review_revision(proof), requirements=plan), indent=2))
        elif args.action == "submit":
            submit(path, proof, rows, args, run)
        elif args.action == "run":
            record_execution(proof, args, result, receipt, resume)
            if not resume:
                save(path, proof)
            return rows
        elif args.action == "merged":
            merged(path, proof, run, args)
        elif args.action == "confirm":
            confirm(path, proof, args)
        elif args.action == "gate":
            gate(proof, rows)
            target = dict(issue=run["issue"], attempt=run["attempt"], sha=args.sha)
            if after:
                post_gate(proof, args.close)
                target.update(merged=proof["merged"], stage="close" if args.close else "post")
            elif args.pr is not None:
                target = merge_target(args.pr, args.number, run, proof)
                require(proof["delivery"] == "merge", "Merge outside assigned scope")
                base, tree = fresh_base(proof, args.pr, allow_advance=True)
                if args.authorize:
                    proof["authorization"] = dict(number=args.number, sha=args.sha, base_sha=base, tree=tree)
                    save(path, proof)
            elif args.publish:
                require(proof["delivery"] != "local", "Publication outside assigned scope")
                fresh_base(proof, allow_advance=True)
            print(json.dumps(target))


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("ticket")
    actions = parser.add_subparsers(dest="action", required=True)
    plan = actions.add_parser("plan")
    plan.add_argument("--base", required=True)
    plan.add_argument("--remote", default="origin")
    plan.add_argument("--policy", default="", help="Repository policy source")
    plan.add_argument("--required", action="append", default=[], help="Required CI name (repeatable)")
    plan.add_argument("--related", action="append", default=[], metavar="PATH",
                      help="File or directory used by the checks (repeat for all inputs, default: whole repository)")
    plan.add_argument("--delivery", choices=("local", "review", "merge"), default="local")
    plan.add_argument("--after-merge", action="append", default=[], metavar="ID=REQUIREMENT")
    plan.add_argument("--accept", action="append", default=[], metavar="ID=REQUIREMENT")
    plan.add_argument("--close", action="store_true", help="Assignment explicitly includes issue closure")
    candidate = actions.add_parser("candidate")
    candidate.add_argument("--base-sha", help="Verified full target SHA. Required for publication.")
    run = actions.add_parser("run")
    gate_parser = actions.add_parser("gate")
    stage = gate_parser.add_mutually_exclusive_group()
    stage.add_argument("--number", type=int, help="Check live PR/MR JSON on stdin before merge")
    stage.add_argument("--publish", action="store_true")
    stage.add_argument("--post", action="store_true")
    stage.add_argument("--close", action="store_true")
    gate_parser.add_argument("--authorize", action="store_true", help="Record the final merge preflight")
    merge = actions.add_parser("merged")
    merge.add_argument("--number", type=int, required=True)
    merge.add_argument("--commit", required=True)
    confirm_parser = actions.add_parser("confirm")
    review = actions.add_parser("submit")
    for action in (candidate, run, gate_parser, actions.add_parser("brief"), review, merge, confirm_parser):
        action.add_argument("sha")
    confirm_parser.add_argument("commit")
    confirm_parser.add_argument("stage", choices=("post", "acceptance"))
    confirm_parser.add_argument("key")
    confirm_parser.add_argument("result", choices=("PASS", "FAIL", "QUESTION"))
    confirm_parser.add_argument("note")
    review.add_argument("thread")
    review.add_argument("revision")
    for flag in ("--changed-by", "--verify-with"):
        candidate.add_argument(flag, nargs=4, metavar=("THREAD", "PROVIDER", "MODEL", "FAMILY"),
                               action="append", required=True)
    candidate.add_argument("--same-family-reason", default="", help="Explicitly authorized exception")
    resources.options(run)
    run.add_argument("thread")
    run.add_argument("ids", help="Comma-separated check IDs")
    run.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    try:
        # Hooks and launchers can export an unrelated index or worktree into a detached run.
        for key in git("rev-parse", "--local-env-vars").splitlines():
            os.environ.pop(key, None)
        os.environ["GIT_NO_REPLACE_OBJECTS"] = "1"
        if args.action in ("gate", "merged"):
            require(not getattr(args, "authorize", False) or args.number, "Use --authorize with --number")
            args.pr = None
            if args.number is not None:
                args.pr = json.load(sys.stdin)
                require(args.number > 0 and isinstance(args.pr, dict), "Expected live PR/MR data")
        elif args.action == "submit":
            args.findings = json.load(sys.stdin)
        if args.action != "run":
            update(args)
            return
        require(args.command, "Provide the check command after --")
        receipt = uuid.uuid4().hex
        rows = update(args, receipt=receipt)
        test = any(rows[key]["kind"] == "test" for key in args.ids.split(","))
        with resources.capacity(args):
            update(args, receipt=receipt, resume=True)
            result = execute(args, test)
        update(args, result, receipt)
        print(f"{args.thread} {args.ids} {args.sha} {receipt}")
    except (ValueError, KeyError, TypeError, AttributeError, OSError, subprocess.SubprocessError, ET.ParseError) as error:
        parser.exit(1, f"verify.py: {error}\n")


if __name__ == "__main__":
    main()
