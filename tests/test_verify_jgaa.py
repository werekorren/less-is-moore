"""Small independent tests of the reviewer-driver integrity and reporting logic."""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
import verify_jgaa as v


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
            for names in (["../secret"], ["/absolute"], ["./a", "a"]):
                manifest.write_text("".join("0" * 64 + "  " + name + "\n" for name in names))
                with self.assertRaises(RuntimeError):
                    v.manifest_entries(root)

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
            shutil.copy2(v.ROOT / "verify_jgaa.py", root / "verify_jgaa.py")
            archive = root / "jgaa"
            archive.mkdir()
            (archive / "payload").write_text("incorrect bytes")
            (archive / "SHA256SUMS").write_text("0" * 64 + "  ./payload\n")
            out = root / "output"
            proc = subprocess.run([sys.executable, str(root / "verify_jgaa.py"), "--output", str(out)], capture_output=True, text=True)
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
