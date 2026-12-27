"""Small independent tests of the reviewer-driver integrity and reporting logic."""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
import verify as v


class ReviewerDriverTests(unittest.TestCase):
    def test_manifest_integrity_and_tamper(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "a.txt").write_bytes(b"abc\r\n")
            h = hashlib.sha256((root / "a.txt").read_bytes()).hexdigest()
            (root / "SHA256SUMS").write_text(f"{h}  ./a.txt\n")
            entries = v.manifest_entries(root)
            self.assertEqual(entries, {"a.txt": h})
            with (root / "log").open("w") as log:
                self.assertIn("Verified 1 SHA-256 payload digests.", v.integrity(root, entries, log))
                (root / "a.txt").write_bytes(b"abc\n")
                with self.assertRaisesRegex(RuntimeError, "SHA-256 mismatch"):
                    v.integrity(root, entries, log)

    def test_manifest_rejects_traversal_and_duplicate(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            manifest = root / "SHA256SUMS"
            for names in (["../secret"], ["/absolute"], ["./a", "a"], ["./v1_arxiv/main.c"]):
                manifest.write_text("".join("0" * 64 + "  " + name + "\n" for name in names))
                with self.assertRaises(RuntimeError):
                    v.manifest_entries(root)

    def test_current_coverage_excludes_only_legacy_directory(self):
        self.assertEqual(
            v.current_tracked_paths([
                "ai_optimized/SHA256SUMS",
                "ai_optimized/solver/main.c",
                "ai_optimized/v1_arxiv/main.c",
                "ai_optimized/v1_arxiv/nested/extra.txt",
                "ai_optimized/v1_arxiv_extra.txt",
                "human_baseline/main.c",
                ""
            ]),
            {"SHA256SUMS", "solver/main.c", "v1_arxiv_extra.txt"}
        )

    def test_git_coverage_rejects_unlisted_current_file(self):
        if not shutil.which("git"):
            self.skipTest("Git not installed")
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            archive = root / "ai_optimized"
            (archive / "v1_arxiv").mkdir(parents=True)
            (archive / "v1_arxiv" / "old.c").write_text("legacy")
            (archive / "current.c").write_text("current")
            h = hashlib.sha256((archive / "current.c").read_bytes()).hexdigest()
            (archive / "SHA256SUMS").write_text(f"{h}  ./current.c\n")
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            subprocess.run(["git", "-C", str(root), "add", "ai_optimized"], check=True)
            with patch.object(v, "ROOT", root), (root / "log").open("w") as log:
                entries = v.manifest_entries(archive)
                self.assertIn("v1_arxiv/ excluded", " ".join(v.integrity(archive, entries, log, check_git=True)))
                (archive / "extra.c").write_text("unlisted")
                subprocess.run(["git", "-C", str(root), "add", "ai_optimized/extra.c"], check=True)
                with self.assertRaisesRegex(RuntimeError, "Manifest coverage mismatch"):
                    v.integrity(archive, entries, log, check_git=True)

    def test_evidence_markers_cannot_silently_disappear(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "test.log"
            with path.open("w") as log:
                print("PASS verified counts", file=log)
                self.assertEqual(v.observed(log, r"^PASS verified"), ["PASS verified counts"])
                with self.assertRaisesRegex(RuntimeError, "Expected evidence marker missing"):
                    v.observed(log, r"^MISSING")

    def test_invalid_archive_aborts_cli_before_running_code(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            shutil.copy2(v.ROOT / "verify.py", root / "verify.py")
            archive = root / "ai_optimized"
            archive.mkdir()
            (archive / "payload").write_text("incorrect bytes")
            (archive / "SHA256SUMS").write_text("0" * 64 + "  ./payload\n")
            out = root / "output"
            proc = subprocess.run([sys.executable, str(root / "verify.py"), "--output", str(out)], capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            report = json.loads((out / "report.json").read_text())
            self.assertTrue(report["complete"])
            self.assertEqual(report["status"], "FAIL")
            self.assertEqual(report["steps"][0]["status"], "FAIL")
            self.assertTrue(all(x["status"] == "SKIP" for x in report["steps"][1:]))
            self.assertIn("SHA-256 mismatch", (out / "report.md").read_text())

    def test_pass_fail_skip_report(self):
        with tempfile.TemporaryDirectory() as td:
            report = v.Report(Path(td), "data")
            self.assertTrue(report.run("ok", "Test", "Integrity", "Test one.", lambda log: (["Exact result"], [])))
            def fail(log):
                raise RuntimeError("Intentional failure")
            self.assertFalse(report.run("bad", "Failure", "Integrity", "Test two.", fail))
            report.skip("not_run", "Skip", "Fresh execution", "Test three.", "Data-only profile")
            self.assertEqual(report.write(complete=True), "FAIL")
            data = json.loads((Path(td) / "report.json").read_text())
            self.assertEqual(data["status"], "FAIL")
            self.assertTrue(data["complete"])
            self.assertEqual([x["status"] for x in data["steps"]], ["PASS", "FAIL", "SKIP"])
            self.assertEqual(data["summary"]["fail"], 1)
            self.assertIn("Intentional failure", (Path(td) / "report.md").read_text())


if __name__ == "__main__":
    unittest.main()
