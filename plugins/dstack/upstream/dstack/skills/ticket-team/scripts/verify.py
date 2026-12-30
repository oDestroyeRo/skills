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
import xml.etree.ElementTree as ET

sys.dont_write_bytecode = True
from ticket import forge_ref, locked, read_json, write_atomic


def require(condition, message):
    if not condition:
        raise ValueError(message)


def checks(path):
    require(not path.is_symlink(), "Refusing a CHECKS.md symlink")
    lines = path.read_text(encoding="utf-8").split("\n## Talk\n", 1)[0].strip().splitlines()
    header = "| ID | Kind | What must be true | Builder evidence | Checker result |"
    require(len(lines) >= 3 and lines[0] == header and lines[1] == "| --- | --- | --- | --- | --- |",
            "Expected the CHECKS.md table and at least one check")
    rows = {}
    for line in lines[2:]:
        fields = [field.strip() for field in line.split("|")]
        require(len(fields) == 7 and not fields[0] and not fields[-1], "Malformed check row")
        key, kind, requirement, builder, checker = fields[1:-1]
        require(re.fullmatch(r"[\w.-]+", key) and key not in rows and requirement
                and kind in ("test", "command", "inspect"), f"Invalid or duplicate check {key}")
        rows[key] = dict(kind=kind, requirement=requirement, builder=builder, checker=checker)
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


def independent(writers, checkers, exception):
    require(writers and checkers, "Record every writer and checker, including helpers")
    for checker in checkers:
        for writer in writers:
            require(checker["thread"] != writer["thread"] and
                    checker["model"].casefold().split("/")[-1] != writer["model"].casefold().split("/")[-1],
                    "A writer's thread or model cannot check the candidate")
            require(checker["family"] != writer["family"] or exception.strip(),
                    "Choose a checker outside every writer's model family")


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


def execute(sha, argv, test):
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
        code = subprocess.run(command, cwd=tree, env=env).returncode
        clean()
        require(code == 0, f"Check exited with status {code}")
        return dict(sha=sha, command=argv, exit=code, passed=passed_tests(report) if test else None)


def gate(proof, rows):
    for key, row in rows.items():
        for role, roster in (("builder", "writers"), ("checker", "checkers")):
            result = proof["results"].get(role + "/" + key)
            require(result and result.get("sha") == proof["sha"] and result.get("exit") == 0 and
                    result.get("command") and result.get("receipt") and
                    result.get("thread") in [m["thread"] for m in proof[roster]] and
                    (row["kind"] != "test" or (result.get("passed") or 0) > 0),
                    f"Missing successful {role} execution for {key}")
            prefix = (["PASS"] if role == "checker" else []) + [proof["sha"], result["receipt"]]
            fields = row[role].split()
            require(fields[:len(prefix)] == prefix and len(fields) > len(prefix),
                    f"Missing or outdated {role} verdict or evidence for {key}")


def merge_target(pr, number, run, proof):
    """Validate the complete, current T3 pull_request_read structuredContent."""
    sha = proof["sha"]
    repo, request_number = forge_ref(pr["url"], request=True)
    require(request_number == pr["number"] == number and repo == run["issue"].split("#")[0] and
            pr["repository"].casefold() in (repo, repo.split("/", 1)[1]) and
            pr["baseBranch"] == proof["base"] and pr["headSha"] == sha,
            "Wrong repository, request, base or head")
    require(pr["state"] == "open" and pr["isDraft"] is False and pr["mergeability"] == "mergeable" and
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


def record_execution(proof, args, result, receipt):
    roster = proof["writers" if args.role == "builder" else "checkers"]
    require(any(m["thread"] == args.thread for m in roster), "Unregistered verification thread")
    ids = args.ids.split(",")
    require(set(ids) <= proof["plan"].keys() and len(set(ids)) == len(ids), "Unknown or duplicate check ID")
    # Invalidate previous passes before executing. A late completion cannot overwrite a retry.
    for key in ids:
        slot = args.role + "/" + key
        if result is None:
            proof["results"][slot] = {"running": receipt}
        else:
            require(proof["results"].get(slot) == {"running": receipt}, "Superseded execution")
            proof["results"][slot] = dict(result, receipt=receipt, thread=args.thread)


def update(args, result=None, receipt=None):
    with locked(args.ticket) as (directory, run):
        path = directory / "PROOF.json"
        proof = read_json(path)
        if proof and proof["attempt"] != run["attempt"]:
            proof = None
        rows = checks(directory / "CHECKS.md")
        plan = {key: [row["kind"], row["requirement"]] for key, row in rows.items()}
        if args.action == "plan":
            require(bool(args.policy.strip()) == bool(args.required) and all(s.strip() for s in args.required),
                    "Provide both the policy source and exact required check names, or defer merge")
            if proof:
                require(proof["plan"].keys() <= plan.keys() and
                        all(plan[k][0] == v[0] for k, v in proof["plan"].items()) and
                        set(proof["required"]) <= set(args.required) and args.base == proof["base"],
                        "Cannot drop or downgrade planned checks or change the target")
            proof = dict(attempt=run["attempt"], plan=plan, base=args.base, policy=args.policy,
                         required=args.required, writers=proof["writers"] if proof else [])
            write_atomic(path, json.dumps(proof, indent=2) + "\n")
            return

        require(proof and proof["plan"] == plan, "Missing or changed plan. Reconcile CHECKS.md first.")
        require_head(args.sha)
        if args.action == "candidate":
            # Remember contributors across repairs and failovers. A roster change voids all receipts.
            for values in args.writer:
                writer = member(values)
                if writer not in proof["writers"]:
                    proof["writers"].append(writer)
            proof.update(sha=args.sha, checkers=[member(v) for v in args.checker],
                         exception=args.same_family_reason, results={})
            write_atomic(path, json.dumps(proof, indent=2) + "\n")
        require(proof.get("sha") == args.sha, "Record the current candidate and roster first")
        independent(proof["writers"], proof["checkers"], proof["exception"])
        if args.action == "gate":
            gate(proof, rows)
            target = (merge_target(args.pr, args.number, run, proof) if args.pr is not None else
                      dict(issue=run["issue"], attempt=run["attempt"], sha=args.sha))
            print(json.dumps(target))
        elif args.action == "run":
            record_execution(proof, args, result, receipt)
            write_atomic(path, json.dumps(proof, indent=2) + "\n")
            return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("ticket")
    actions = parser.add_subparsers(dest="action", required=True)
    plan = actions.add_parser("plan")
    plan.add_argument("--base", required=True)
    plan.add_argument("--policy", default="", help="Repository policy source")
    plan.add_argument("--required", action="append", default=[], help="Required CI name (repeatable)")
    candidate = actions.add_parser("candidate")
    run = actions.add_parser("run")
    gate_parser = actions.add_parser("gate")
    gate_parser.add_argument("--number", type=int, help="Check live PR/MR JSON on stdin before merge")
    for action in (candidate, run, gate_parser):
        action.add_argument("sha")
    for flag in ("--writer", "--checker"):
        candidate.add_argument(flag, nargs=4, metavar=("THREAD", "PROVIDER", "MODEL", "FAMILY"),
                               action="append", required=True)
    candidate.add_argument("--same-family-reason", default="", help="Explicitly authorized exception")
    run.add_argument("role", choices=["builder", "checker"])
    run.add_argument("thread")
    run.add_argument("ids", help="Comma-separated check IDs")
    run.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    try:
        # Hooks and launchers can export the builder's index or worktree into every child.
        for key in git("rev-parse", "--local-env-vars").splitlines():
            os.environ.pop(key, None)
        os.environ["GIT_NO_REPLACE_OBJECTS"] = "1"
        if args.action == "gate":
            args.pr = None
            if args.number is not None:
                args.pr = json.load(sys.stdin)
                require(args.number > 0 and isinstance(args.pr, dict), "Expected live PR/MR data")
        if args.action != "run":
            update(args)
            return
        require(args.command, "Provide the check command after --")
        receipt = uuid.uuid4().hex
        rows = update(args, receipt=receipt)
        test = any(rows[key]["kind"] == "test" for key in args.ids.split(","))
        result = execute(args.sha, args.command, test)
        update(args, result, receipt)
        print(f"{args.role} {args.ids} {args.sha} {receipt}")
    except (ValueError, KeyError, TypeError, AttributeError, OSError, subprocess.CalledProcessError, ET.ParseError) as error:
        parser.exit(1, f"verify.py: {error}\n")


if __name__ == "__main__":
    main()
