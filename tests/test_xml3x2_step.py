import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CT6 = ROOT / "windows/tools/camera_tests/CT6_memory_read_check"
sys.path.insert(0, str(CT6))
import s3_apply  # noqa: E402
import ct1_common as c  # noqa: E402
import s3_run  # noqa: E402

DESIGN = ROOT / "contrib/a7siii/xml3x2/xml3x2_s3_v1.json"


class Xml3x2StepS3(unittest.TestCase):
    def test_libraries_are_present_and_pinned(self):
        for step in ("X36", "X37", "X38"):
            name, sha, _ = s3_run.WRITE_STEPS[step]
            self.assertEqual(c.sha256((s3_run.S3 / name).read_bytes()), sha, step)

    def test_forms_and_plan(self):
        self.assertEqual(s3_apply.STEPS["xml3x2-check"], ("X36",))
        self.assertEqual(s3_apply.STEPS["xml3x2"], ("X36", "X37"))
        self.assertEqual(s3_apply.STEPS["xml3x2-putback"], ("X38",))
        self.assertEqual(s3_apply.plan_for(s3_apply.STEPS["xml3x2"], True), ("X36", "X37"))
        self.assertEqual(s3_apply.plan_for(s3_apply.STEPS["xml3x2-putback"], False), ("X38",))
        self.assertEqual(s3_apply.plan_for(s3_apply.STEPS["apply"], True)[0], "check")

    def test_write_result_parses_level36_verdict(self):
        saved = s3_run.WHICH
        try:
            s3_run.WHICH = "X36"
            for verdict, want_ok in (("READY", True), ("APPLIED", True), ("NOT READY", False)):
                sample = (
                    "readcheck 1 level 36\n"
                    "== level 36 verdict: %s: test\n"
                    "== done, bytes written before this line: 0\n" % verdict
                ).encode()
                res = s3_run.write_result(sample)
                self.assertEqual(res["s3"]["outcome"], "CHECK " + verdict)
                self.assertEqual(res["s3"]["ok"], want_ok)
        finally:
            s3_run.WHICH = saved

    def test_design_does_not_overlap_ogfile_in_libmpr(self):
        d = json.loads(DESIGN.read_text(encoding="utf8"))
        spans = [(int(p["file_off"], 16), len(p["old"]) // 2) for p in d["patches"]]
        designs_dir = ROOT / "windows/tools/modding/designs"
        for f in sorted(designs_dir.glob("ogfile*.json")):
            for p in json.loads(f.read_text(encoding="utf8")).get("patches", []):
                if p.get("binary") == "libmpr.so":
                    a, n = int(p["file_off"], 16), len(p["old"]) // 2
                    self.assertFalse(any(a < s + m and s < a + n for s, m in spans), "%s overlaps at %#x" % (f.name, a))

    def test_launchers_and_kit_options(self):
        for name in ("xml3x2_apply", "xml3x2_putback"):
            self.assertTrue((ROOT / "macos" / (name + ".command")).is_file(), name)
            self.assertTrue((ROOT / "windows" / (name + ".cmd")).is_file(), name)
        ko = json.loads((ROOT / "desktop/kit_options.json").read_text(encoding="utf8"))
        self.assertIn("--xml3x2", ko["extra"])
        action_args = [tuple(a["args"]) for a in ko["actions"]]
        for want in (("xml3x2-check",), ("xml3x2",), ("xml3x2-putback",)):
            self.assertIn(want, action_args)

    def test_source_and_emulation_log_present(self):
        base = ROOT / "contrib/a7siii/xml3x2"
        for name in ("build_xml3x2.py", "xml3x2_s3_v1.json", "emulation_result_xml3x2.txt", "README.md"):
            self.assertTrue((base / name).is_file(), name)

    def test_cli_selftest_and_dry_run(self):
        for argv in (["xml3x2-check", "--dry-run"], ["xml3x2", "--selftest"], ["xml3x2-putback", "--selftest"], ["apply", "--xml3x2", "--dry-run"]):
            r = subprocess.run([sys.executable, "-I", "-B", str(CT6 / "s3_apply.py")] + argv, capture_output=True, text=True, encoding="utf8", errors="replace")
            self.assertEqual(r.returncode, 0, "%s failed:\n%s\n%s" % (argv, r.stdout, r.stderr))


if __name__ == "__main__":
    unittest.main()
