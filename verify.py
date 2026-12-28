#!/usr/bin/env python3
"""One-command reviewer audit for the current manuscript artifact (Python 3.9+)."""
import argparse
import csv
import hashlib
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / "ai_optimized"
LEGACY_DIR = "v1_arxiv"
SCOPE = [
    "Archived-data checks verify the available records, graph witnesses, exact counters and derived statistics. They do not authenticate the original experiments or supply missing historical raw evidence.",
    "Fresh degree-7/8/9 searches, independent matching oracles and recovery tests check the implementation on bounded test cases; they are not a formal proof of every pruning rule.",
    "The degree-10 audit reconciles the recorded ledgers, regenerates all 932 frontier paths and freshly replays three selected jobs; it is not a new complete degree-10 run or an independently checkable full UNSAT certificate.",
    "External SAT/CP-SAT/GenReg and girthDiamGen logs are audited, not freshly rerun. Timeouts and allocation-related errors are incomplete; recorded exhaustion/UNSAT statuses are not proof certificates.",
    "New timings depend on the machine. The audit regenerates numerical figure coordinates, not the manuscript's rendered plots. No claim is made about degree 57. See ai_optimized/README.md and ai_optimized/VALIDATION.md for archival limitations and long-run recipes.",
]
TEXT_EVIDENCE = {".csv", ".log", ".txt", ".json", ".done", ".verify", ".matrix", ".tex", ".build-flags"}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def manifest_entries(root):
    """Strictly parse the shipped GNU-format manifest; reject unsafe paths."""
    entries = {}
    for number, line in enumerate((root / "SHA256SUMS").read_text(encoding="utf-8").splitlines(), 1):
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        require(match is not None, f"Malformed checksum line {number}")
        digest, raw = match.groups()
        p = PurePosixPath(raw)
        require(not p.is_absolute() and ".." not in p.parts and p.as_posix() != ".", f"Unsafe path: {raw}")
        key = p.as_posix()
        require(p.parts[0] != LEGACY_DIR, f"Original arXiv snapshot is outside the current manifest: {raw}")
        require(key not in entries and key != "SHA256SUMS", f"Duplicate or self-referential manifest path: {raw}")
        entries[key] = digest
    require(entries, "Empty checksum manifest")
    return entries


def current_tracked_paths(raw_paths):
    """Select current artifact Git paths; exclude only the separate v1 snapshot."""
    prefix = "ai_optimized/"
    paths = {p.removeprefix(prefix) for p in raw_paths if p.startswith(prefix)}
    return {p for p in paths if p.split("/", 1)[0] != LEGACY_DIR}


def integrity(root, entries, log, check_git=False):
    """Verify every listed payload, and coverage of all tracked current-artifact files."""
    for name, digest in entries.items():
        path = root / name
        require(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(root.resolve()), f"Missing or unsafe file: {name}")
        require(hashlib.sha256(path.read_bytes()).hexdigest() == digest, f"SHA-256 mismatch: {name}")
    result = [f"Verified {len(entries):,} SHA-256 payload digests."]
    if check_git:
        git = shutil.which("git")
        if git:
            top = subprocess.run([git, "-C", str(ROOT), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
            if top.returncode == 0 and Path(top.stdout.strip()).resolve() == ROOT.resolve():
                query = subprocess.run([git, "-C", str(ROOT), "ls-files", "-z", "--", "ai_optimized/"], capture_output=True, check=True)
                tracked = current_tracked_paths(query.stdout.decode("utf-8").split("\0"))
                require(tracked == set(entries) | {"SHA256SUMS"}, f"Manifest coverage mismatch: {len(tracked - set(entries) - {'SHA256SUMS'})} unlisted tracked files; {len(set(entries) - tracked)} untracked listed files")
                result.append(f"All {len(tracked):,} tracked current-artifact files covered (including the manifest itself; v1_arxiv/ excluded).")
            else:
                result.append("No Git index available; manifest payloads were verified, not tracked-file coverage.")
        else:
            result.append("Git not installed; manifest payloads were verified, not tracked-file coverage.")
    for line in result:
        print(line, file=log)
    return result


def snapshot(source, target, entries):
    """Copy only verified archive files, not unrelated/generated checkout files."""
    for name in [*entries, "SHA256SUMS"]:
        dest = target / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / name, dest)


def read_csv(path):
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def command(argv, cwd, log, env):
    print(f"Command: {shlex.join(str(x) for x in argv)}\nWorking directory: {cwd}\n", file=log, flush=True)
    status = subprocess.run([str(x) for x in argv], cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT).returncode
    if status:
        raise RuntimeError(f"Command exited with status {status}")


def observed(log, *patterns):
    """Select actual evidence lines; missing expected markers are errors."""
    log.flush()
    lines = Path(log.name).read_text(encoding="utf-8", errors="replace").splitlines()
    result = []
    for pattern in patterns:
        matches = [line for line in lines if re.search(pattern, line)]
        require(matches, f"Expected evidence marker missing: {pattern}")
        for line in matches:
            if line not in result:
                result.append(line)
    return result


def preserve_text(source, target):
    """Keep generated logs, ledgers, CSVs and build flags, but not binaries."""
    if not source.exists():
        return
    for p in source.rglob("*"):
        if p.is_file() and not p.is_symlink() and p.suffix in TEXT_EVIDENCE:
            dest = target / p.relative_to(source)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, dest)


def tool_info(argv):
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=10)
        return (p.stdout.strip() or p.stderr.strip()).splitlines()[0] if p.returncode == 0 and (p.stdout.strip() or p.stderr.strip()) else "unavailable"
    except (OSError, subprocess.SubprocessError):
        return "unavailable"


def md_escape(value):
    return str(value).replace("|", "\\|").replace("\n", " ")


class Report:
    def __init__(self, out, profile):
        self.out = out
        self.logdir = out / "logs"
        self.evidence = out / "evidence"
        self.logdir.mkdir()
        self.evidence.mkdir()
        self.started = datetime.now(timezone.utc).isoformat()
        self.timer = time.monotonic()
        self.meta = {"profile": profile, "started_utc": self.started,
                     "git_commit": tool_info(["git", "-C", str(ROOT), "rev-parse", "HEAD"]),
                     "platform": platform.platform(), "python": sys.version.split()[0],
                     "gcc": tool_info(["gcc", "--version"]), "make": tool_info(["make", "--version"]),
                     "logical_cpus": os.cpu_count(), "python_assertions_in_children": True,
                     "archive_manifest_sha256": hashlib.sha256((ARCHIVE / "SHA256SUMS").read_bytes()).hexdigest() if (ARCHIVE / "SHA256SUMS").is_file() else None}
        self.steps = []
        self.scope = SCOPE
        self.write(complete=False)

    def write(self, complete=False):
        status = "FAIL" if any(s["status"] == "FAIL" for s in self.steps) else "PASS" if complete else "IN_PROGRESS"
        totals = {k.lower(): sum(s["status"] == k for s in self.steps) for k in ("PASS", "FAIL", "SKIP")}
        totals["elapsed_seconds"] = round(time.monotonic() - self.timer, 3)
        payload = {"schema_version": 1, "status": status, "complete": complete, "environment": self.meta, "summary": totals, "steps": self.steps, "limitations": self.scope}
        (self.out / "report.json").write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        lines = ["# Less is Moore — reviewer audit", "", f"**Result: {status}** · Profile: `{self.meta['profile']}`", "", f"{totals['pass']} passed, {totals['fail']} failed, {totals['skip']} skipped; {totals['elapsed_seconds']:.1f} seconds elapsed.", "", "## Execution environment", ""]
        lines += [f"- **{k.replace('_', ' ')}:** {v}" for k, v in self.meta.items()]
        lines += ["", "## Check results", "", "| Check | Evidence type | Status | Seconds | Raw log |", "|---|---|---:|---:|---|"]
        for s in self.steps:
            link = f"[log]({s['log']})" if s.get("log") else "—"
            lines.append(f"| {md_escape(s['name'])} | {s['kind']} | {s['status']} | {s['seconds']:.2f} | {link} |")
        for s in self.steps:
            lines += ["", f"### {s['name']} — {s['status']}", "", s["explanation"]]
            if s.get("error"):
                lines += ["", f"**Diagnostic:** {s['error']}"]
            if s.get("observations"):
                lines += ["", "Observed in this run:"] + [f"- {line}" for line in s["observations"]]
            if s.get("outputs"):
                lines += ["", "Generated evidence: "] + [f"- [`{p}`]({p})" for p in s["outputs"]]
            if s.get("log"):
                lines += ["", f"[Full command and output]({s['log']})"]
        lines += ["", "## What this report does not establish", ""] + [f"- {x}" for x in self.scope]
        lines += ["", "Machine-readable results are in `report.json`; `logs/` and `evidence/` retain the corresponding observations and generated data.", ""]
        (self.out / "report.md").write_text("\n".join(lines), encoding="utf-8")
        return status

    def run(self, key, name, kind, explanation, action):
        start = time.monotonic()
        path = self.logdir / f"{key}.log"
        result = {"id": key, "name": name, "kind": kind, "explanation": explanation, "log": path.relative_to(self.out).as_posix(), "observations": [], "outputs": []}
        print(f"[RUN] {name}", flush=True)
        with path.open("w", encoding="utf-8") as log:
            try:
                result["observations"], result["outputs"] = action(log)
                result["status"] = "PASS"
            except Exception as exc:
                result.update(status="FAIL", error=str(exc))
                traceback.print_exc(file=log)
        result["seconds"] = round(time.monotonic() - start, 3)
        self.steps.append(result)
        print(f"[{result['status']}] {name} ({result['seconds']:.1f} s)", flush=True)
        if result["status"] == "FAIL":
            print(f"  {result['error']} — see {path}", flush=True)
        self.write()
        return result["status"] == "PASS"

    def skip(self, key, name, kind, explanation, reason):
        self.steps.append({"id": key, "name": name, "kind": kind, "explanation": explanation, "status": "SKIP", "seconds": 0.0, "error": reason, "observations": [], "outputs": []})
        self.write()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("reviewer", "data"), default="reviewer", help="reviewer: archived and fresh bounded checks (default); data: no C builds")
    parser.add_argument("--output", type=Path, help="new results directory (default: reviewer-results/<UTC timestamp>)")
    args = parser.parse_args()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    out = (args.output or ROOT / "reviewer-results" / stamp).resolve()
    if out.is_relative_to(ARCHIVE.resolve()):
        parser.error("Use an output directory outside ai_optimized/ (current and arXiv artifacts)")
    try:
        out.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        parser.error(f"Output must be a new directory: {out}")
    env = {k: v for k, v in os.environ.items() if not k.startswith("MOORE_") and k != "PYTHONOPTIMIZE"}
    env.update(PYTHONDONTWRITEBYTECODE="1", PYTHONUNBUFFERED="1", OMP_DYNAMIC="false")
    report = Report(out, args.profile)
    print(f"Output: {out}", flush=True)

    with tempfile.TemporaryDirectory(prefix="moore-review-") as temp:
        temp = Path(temp)
        work = temp / "ai_optimized"
        entries = {}

        def start(log):
            entries.update(manifest_entries(ARCHIVE))
            figs = integrity(ARCHIVE, entries, log, check_git=True)
            snapshot(ARCHIVE, work, entries)
            integrity(work, entries, log)
            figs.append("Verified a clean temporary copy of every listed payload before executing any archived code.")
            return figs, []

        def run_python(path, log, *argv, cwd=None):
            command([sys.executable, path, *argv], cwd or work, log, env)

        def script(path, *patterns, cwd=None):
            def action(log):
                run_python(path, log, cwd=cwd)
                return observed(log, *patterns), []
            return action

        def external(log):
            original = work / "data/external_comparison"
            copied = temp / "external_comparison"
            shutil.copytree(original, copied)
            run_python("verify_all.py", log, cwd=copied)
            actual = read_csv(copied / "results.csv")
            require(actual == read_csv(original / "results.csv"), "Regenerated external comparison differs from archived CSV")
            dest = report.evidence / "external_comparison.csv"
            shutil.copy2(copied / "results.csv", dest)
            counts = Counter(r["result"] for r in actual)
            summary = [f"Regenerated all {len(actual)} external comparison records; exact field-by-field agreement with archived CSV.", "Recorded outcomes: " + ", ".join(f"{k}: {v}" for k, v in sorted(counts.items())) + "."]
            summary.extend(observed(log, r"^Independently verified \d+ degree-7 graphs", r"^K=9 level-2 functional regression", r"TIMEOUT.*core=censored"))
            return summary, [dest.relative_to(out).as_posix()]

        def girthdiam(log):
            source = work / "data/external_comparison/girthdiamgen"
            # Ensure the tested MooreSearch source is the identical released source,
            # not merely a similarly named executable.
            files = 0
            for line in (source / "specialized_source_sha256.txt").read_text().splitlines():
                digest, name = line.split("  ", 1)
                require(name == Path(name).name and re.fullmatch(r"[0-9a-f]{64}", digest), "Invalid specialized source manifest row")
                require(hashlib.sha256((work / "solver" / name).read_bytes()).hexdigest() == digest,
                        f"girthDiamGen comparison: specialized release source mismatch: {name}")
                files += 1
            require(files == 10, "Expected all ten specialized build/verifier source hashes")
            dest = report.evidence / "girthdiamgen.csv"
            command(["bash", "check.sh", dest], source, log, env)
            rows = read_csv(dest)
            require(sum(int(r["n_trials"]) for r in rows) == 44, "Unexpected girthDiamGen trial count")
            summary = [f"All {files} MooreSearch source hashes match the released solver; third-party source is pinned by Git blob and SHA-256 manifests (not fetched in this audit)."]
            summary += observed(log, r"^PASS archive file hashes", r"^PASS k=", r"^  .*elapsed.*cap", r"^PASS 44 trial records; 10 independently checked positive witnesses", r"^PASS archived results.csv agrees")
            return summary, [dest.relative_to(out).as_posix()]

        def figures(log):
            dest = report.evidence / "figure_data"
            run_python("scripts/figure_data.py", log, "--output", dest)
            return observed(log, r"^Coordinates generated:"), [p.relative_to(out).as_posix() for p in sorted(dest.glob("*.csv"))]

        def fresh(path, name, arguments, patterns, cwd=None, summarize=None):
            def action(log):
                dest = temp / name
                try:
                    run_python(path, log, *arguments, "--output", dest, cwd=cwd)
                    obs = observed(log, *patterns)
                    if summarize:
                        obs += summarize(dest)
                finally:
                    preserve_text(dest, report.evidence / name)
                outputs = sorted(p.relative_to(out).as_posix() for p in (report.evidence / name).rglob("*") if p.is_file())
                # Link a small index of the main generated records; all raw files remain in the evidence directory.
                selected = [p for p in outputs if p.endswith(("results.csv", "times.csv", "frontier.txt"))]
                return obs, selected[:8] or [f"evidence/{name}/"]
            return action

        def quick_summary(dest):
            rows = read_csv(dest / "results.csv")
            require(len(rows) == 6 and {(r["revision"], r["degree"]) for r in rows} == {(rev, str(k)) for rev in ("sum_to_j", "latest") for k in (7, 8, 9)}, "Unexpected number or set of small-degree results")
            return [f"{r['revision']}, k={r['degree']}: {r['result']}, {r['actual_jobs']} jobs, {r['nodes']} nodes, {r['assignments']} assignments (CHECK={r['check']})." for r in rows]

        def filters(log):
            command(["make", "test-filters"], work / "solver", log, env)
            return observed(log, r"^PASS K=9:.*exhaustive subset DP", r"^PASS K=10:.*exhaustive subset DP"), []

        def finish(log):
            # Detect any alteration to listed files or the manifest in either copy.
            require(all(hashlib.sha256((p / "SHA256SUMS").read_bytes()).hexdigest() == report.meta["archive_manifest_sha256"] for p in (ARCHIVE, work)), "Manifest bytes changed during the audit")
            require(manifest_entries(ARCHIVE) == entries and manifest_entries(work) == entries, "Manifest entries changed during the audit")
            a = integrity(ARCHIVE, entries, log, check_git=True)
            integrity(work, entries, log)
            return a + ["All listed bytes in the original and tested copy are unchanged after the checks."], []

        archived = [
            ("02_data", "Archived experimental data", "Archived records", "Recomputes recorded statistics, validates graph witnesses, reconciles the degree-10 ledgers and checks the independent partial-extendibility labels. These are checks of available historical evidence, not new full experiments.", script("scripts/verify_data.py", r"^All 90 runs checked:", r"^PASS: all L6 durable records", r"^PASS: both independently verified graphs", r"^PASS (V_check2|V_timing|extendibility_L1_check2|extendibility_L1_timing):", r"^Verified 360 raw runs", r"^Reproduced K=8 L1 solver-wall ratio:", r"^Controlled K=9 earlier-vs-path-kernel ratio:", r"^Primary archived data checks passed\.")),
            ("03_external", "External solver comparison", "Archived records", "Revalidates the degree-7 graph matrices and reconstructs comparison rows from the archived C, SAT, CP-SAT and GenReg logs. Censored runs stay separate; external UNSAT outcomes are not independently certified.", external),
            ("03b_girthdiam", "Paired girthDiamGen comparison", "Archived records", "Checks 44 final trial records, independently validates ten degree-7 witnesses, checks matching degree-8/9 exhaustion counts and explicit degree-10 resource outcomes, and reconstructs the paired statistics. No external executable is fetched or rerun.", girthdiam),
            ("04_repeat", "Cumulative kernel repeats", "Archived records", "Checks all 60 matched-prefix raw logs, ordered frontiers, source correspondence and derived timing statistics.", script("scripts/verify_cycle2.py", r"^VERIFIED: 60 raw logs")),
            ("05_symmetry", "Symmetry witnesses", "Independent check", "Independently verifies prefix normalizations, witnessed deletions and capped unknown cases; this is a finite audit of archived traces.", script("scripts/verify_symmetry_witnesses.py", r"^VERIFIED .*prefix permutations")),
            ("06_figures", "Numerical figure data", "Regeneration", "Regenerates ablation and degree-10 work-distribution coordinates directly from archived measurements; does not compare the rendered manuscript plots.", figures),
        ]
        compiled = [
            ("07_quick", "Measured and latest small-degree solver", "Fresh execution", "Builds both source revisions at CHECK=2; independently verifies positive degree-7 adjacency matrices and requires complete degree-8/9 exhaustion with exact work counts.", fresh("scripts/reproduce.py", "small_degrees", ["quick", "--check", "2"], [r"^OK: n=50, degree=7, girth=5", r"^All configurations passed;"], summarize=quick_summary)),
            ("08_human", "Original human baseline", "Fresh execution", "Builds the original baseline and independently verifies its new degree-7 graph. This is a functional check, not a new performance benchmark.", fresh("human_baseline/reproduce.py", "human7", ["--repeats", "1"], [r"^OK: n=50, degree=7, girth=5", r"^Run\s+1:.*verified_graph"])),
            ("09_filters", "Matching-filter oracles", "Fresh execution", "Compares the optimized path and block matching filters with exhaustive subset-DP oracles at degrees 9 and 10 (24,000 instances in total).", filters),
            ("10_regression", "Solver regression", "Fresh execution", "Exercises the latest solver at validation levels 0, 1 and 2, comparing complete negative-search counters and checking a degree-7 graph.", script("regression.py", r"^PASS K=[89] CHECK=[012] optimized:", r"^ALL REGRESSION TESTS PASSED", cwd=work / "solver")),
            ("11_recovery", "Graceful checkpoint recovery", "Fresh execution", "Interrupts and resumes controlled searches, checking checkpoint accounting and exact per-job paths, counts and depth bins against an uninterrupted reference.", fresh("graceful_tests.py", "graceful_recovery", [], [r"^PASS graceful SIGINT:", r"^PASS graceful SIGTERM:", r"^PASS: all .*job paths"], cwd=work / "solver")),
            ("12_k10", "Degree-10 frontier and selected job replay", "Limited fresh replay", "Regenerates every recorded frontier path and independently replays jobs 0, 345 and 346 at CHECK=2 with exact paths and counts. This is not a full degree-10 rerun.", fresh("scripts/reproduce.py", "k10_audit", ["k10-audit"], [r"^MATCH: all 932 exact frontier paths", r"^MATCH: job (0|345|346),", r"^Manifest and three independent replays matched;"])),
        ]
        ok = report.run("01_integrity", "Archive integrity and clean test copy", "Integrity", "Checks every SHA-256 digest and, in a Git clone, verifies coverage of all tracked current-artifact files. The separate arXiv snapshot is intentionally excluded. Only listed files are copied to a fresh temporary test directory.", start)
        if ok:
            for step in archived:
                report.run(*step)
            for step in compiled:
                if args.profile == "reviewer":
                    report.run(*step)
                else:
                    report.skip(*step[:4], "Data-only profile; no compilation requested.")
            report.run("13_integrity_after", "Post-execution integrity", "Integrity", "Verifies that no listed evidence or source file changed during the audit, including in the clean test copy.", finish)
        else:
            for step in [*archived, *compiled]:
                report.skip(*step[:4], "Initial integrity verification failed; archived code was not executed.")
            report.skip("13_integrity_after", "Post-execution integrity", "Integrity", "Check for changes after execution.", "No test copy executed.")

    status = report.write(complete=True)
    print(f"\n{status}: {sum(s['status']=='PASS' for s in report.steps)} passed, {sum(s['status']=='FAIL' for s in report.steps)} failed, {sum(s['status']=='SKIP' for s in report.steps)} skipped.\nRead {out / 'report.md'}\nMachine-readable: {out / 'report.json'}", flush=True)
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
