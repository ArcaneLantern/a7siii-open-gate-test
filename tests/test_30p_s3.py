# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 mlafx
# Based on Arcane Lantern's work, https://github.com/ArcaneLantern (A7S III open gate test kit); see NOTICE.
"""Offline tests for open gate at 29.97p (2026-12-13, 29.97p contribution): the forms apply30 / putback30 (steps P5 / P6, Q19 / Q20)
and apply4224_30 / putback4224_30 (steps T5 / T6, F19 / F20, and W19 / W20 with --rate300).

On a camera: apply30 and apply4224_30 (the apply steps P5, Q19, T5, F19) ran on one A7S III 5.01, NTSC, on 2026-12-13 in XAVC S 4K
4:2:2 10-bit. The put back steps P6, Q20, T6, F20 and the forms putback30 / putback4224_30 have NOT run on a camera (the tester put
back by a battery pull); W19 / W20 (300 Mbps), XAVC HS 4K, --no-meta at 29.97p and PAL have not run either. Nothing here talks to a
camera: the plans come from s3_apply.py --dry-run.

Always runs (no firmware files required):
  - the ten libraries in helper_s3/ are present, pinned by SHA-256 in s3_run.py, and report their own design
  - the plans of the new forms: step order, the screen steps before the 29.97p steps, the encoder pairing (K19 / J19 -> F19,
    R19 -> W19), the 29.97p steps first in a put back, the refused option combinations, and the undo hint after a stop
  - the level numbers and step prefixes (P, Q, T, F, W) collide with no other step
  - the launchers and desktop/kit_options.json name the forms

Runs additionally when the A7S III 5.01 firmware files are available (A7S3_CPAPP_B / A7S3_FW_DIR, else the kit's extracted copy under
windows/work/extracted/a7s3_501/) and the generators are in windows/tools/modding/s3/:
  - every 29.97p design JSON and header is regenerated into a temporary folder and compared byte for byte with the committed one
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CT6 = ROOT / "windows/tools/camera_tests/CT6_memory_read_check"
GEN = ROOT / "windows/tools/modding/s3"
DESIGNS = ROOT / "windows/tools/modding/designs"
HELPER = CT6 / "helper"
sys.path.insert(0, str(CT6))
import s3_apply  # noqa: E402
import s3_run  # noqa: E402

# step: (design the library reports, level digits)
NEW_STEPS = {
    "P5": ("ogsq30_s3_draft", 5), "P6": ("ogsq30_s3_draft", 6),
    "Q19": ("ogfile2560_30p_s3_draft", 19), "Q20": ("ogfile2560_30p_s3_draft", 20),
    "T5": ("oghx30_s3_draft", 5), "T6": ("oghx30_s3_draft", 6),
    "F19": ("ogfile4224_30p_s3_draft", 19), "F20": ("ogfile4224_30p_s3_draft", 20),
    "W19": ("ogfile4224r300_30p_s3_draft", 19), "W20": ("ogfile4224r300_30p_s3_draft", 20),
}
NEW_PREFIXES = ("P", "Q", "T", "F", "W")
STEP_LINE = re.compile(r"^\s+\d+\. (\S+)\s.*\(library [0-9a-f]{16}\.\.\.\)$")

# 5.01 firmware files the generators read: name -> (partition, path inside it, SHA-256); the same as fw_s3_501.FILES
FW_FILES = {
    "cpapp-b.bin": ("nflasha8", "cpapp-b.bin", "63122fceaeed8934258dba414bb215e4fc48631860eb6537e1b0c84cbe5d6843"),
    "av-cam.bin": ("nflasha3", "av-cam.bin", "27b7ab03f0b7a3ad93329e19a9d6c873cc3b22253edc7b18b2821dca3675666b"),
    "libmpr.so": ("nflasha15", "lib/libmpr.so", "59ea134f5a40166379258126b7ff02c0b36b9846129b22b4cdc7faa52c927459"),
}
# generator: (firmware files it reads, the file it writes, the committed copy it must equal)
GENERATORS = [
    ("make_30p.py", ("cpapp-b.bin",), DESIGNS / "ogsq30_s3_draft.json"),
    ("make_oghx30.py", ("cpapp-b.bin",), DESIGNS / "oghx30_s3_draft.json"),
    ("gen_ogfile30.py", ("av-cam.bin", "libmpr.so"), DESIGNS / "ogfile2560_30p_s3_draft.json"),
    ("gen_ogfile4224_30.py", ("av-cam.bin", "libmpr.so"), DESIGNS / "ogfile4224_30p_s3_draft.json"),
    ("gen_ogfile4224r300_30.py", ("av-cam.bin", "libmpr.so"), DESIGNS / "ogfile4224r300_30p_s3_draft.json"),
    ("gen_ogsq30_write.py", ("cpapp-b.bin",), HELPER / "expected_sites_ogsq30_s3_draft.h"),
    ("gen_oghx30_write.py", ("cpapp-b.bin",), HELPER / "expected_sites_oghx30_s3_draft.h"),
    ("gen_mp30.py", ("av-cam.bin", "libmpr.so"), HELPER / "expected_mp_ogfile2560_30p_s3_draft.h"),
    ("gen_mp4224_30.py", ("av-cam.bin", "libmpr.so"), HELPER / "expected_mp_ogfile4224_30p_s3_draft.h"),
    ("gen_mp4224r30.py", ("av-cam.bin", "libmpr.so"), HELPER / "expected_mp_ogfile4224r300_30p_s3_draft.h"),
]


def _find_firmware():
    """name -> path of each 5.01 file found with the right SHA-256 (missing names are left out)."""
    dirs = []
    if os.environ.get("A7S3_FW_DIR"):
        dirs.append(Path(os.environ["A7S3_FW_DIR"]))
    if os.environ.get("A7S3_CPAPP_B"):
        dirs.append(Path(os.environ["A7S3_CPAPP_B"]).resolve().parents[1])   # .../dev/nflasha8[_unpacked]/cpapp-b.bin -> .../dev
    ex = ROOT / "windows/work/extracted/a7s3_501"
    dirs += [ex / "0700_part_image/dev", ex / "firmware.tar_unpacked/0700_part_image/dev"]
    found = {}
    for name, (part, rel, sha) in FW_FILES.items():
        cands = [Path(os.environ["A7S3_CPAPP_B"])] if name == "cpapp-b.bin" and os.environ.get("A7S3_CPAPP_B") else []
        for d in dirs:
            cands += [d / name, d / part / rel, d / (part + "_unpacked") / rel]
        for c in cands:
            if c.is_file() and hashlib.sha256(c.read_bytes()).hexdigest() == sha:
                found[name] = c
                break
    return found


def dry_run(*args):
    r = subprocess.run([sys.executable, "-I", "-B", str(CT6 / "s3_apply.py"), *args, "--dry-run"],
                       capture_output=True, text=True, encoding="utf8", errors="replace", cwd=str(ROOT))
    steps = [STEP_LINE.match(ln).group(1) for ln in r.stdout.splitlines() if STEP_LINE.match(ln)]
    return r, steps


class ThirtyPS3Test(unittest.TestCase):
    def test_libraries_are_present_and_pinned(self):
        for step, (design, level) in NEW_STEPS.items():
            with self.subTest(step=step):
                name, sha, what = s3_run.WRITE_STEPS[step]
                self.assertEqual(name, "libJit_s3_%s.so" % step)
                path = s3_run.S3 / name
                self.assertTrue(path.is_file(), "missing %s" % path)
                data = path.read_bytes()
                self.assertEqual(hashlib.sha256(data).hexdigest(), sha, step)
                self.assertEqual(s3_run.PINS[step], (name, sha))
                self.assertEqual(data[:4], b"\x7fELF")
                self.assertIn(design.encode(), data)
                self.assertIn(design, what)

    def test_levels_and_prefixes_do_not_collide(self):
        for step, (_, level) in NEW_STEPS.items():
            self.assertEqual(int(step[1:]), level)
            self.assertEqual(s3_run.LEVELS[step] % 100, level, step)
        self.assertEqual({k: s3_run.LEVELS[k] for k in ("P5", "Q19", "T5", "F19", "W19")},
                         {"P5": 2005, "Q19": 2119, "T5": 2205, "F19": 2319, "W19": 2419})
        vals = [s3_run.LEVELS[k] for k in s3_run.LEVELS]
        self.assertEqual(len(set(vals)), len(vals), "two steps share a level number")
        self.assertEqual(len({k.lower() for k in s3_run.WRITE_STEPS}), len(s3_run.WRITE_STEPS), "two step ids differ only in case")
        hundreds = {}                                # each prefix owns its own block of 100 level numbers
        for k in s3_run.WRITE_STEPS:
            hundreds.setdefault(s3_run.LEVELS[k] // 100, set()).add(k[0])
        for block, prefixes in hundreds.items():
            self.assertEqual(len(prefixes), 1, "level block %d00 holds %s" % (block, sorted(prefixes)))
        for p in NEW_PREFIXES:
            owners = {k for k in s3_run.WRITE_STEPS if k[0] == p}
            self.assertEqual(owners, {k for k in NEW_STEPS if k[0] == p}, "prefix %s is also used by %s" % (p, owners))

    def test_forms_and_constants(self):
        self.assertEqual(s3_apply.STEPS["apply30"], ("L5", "L16", "L19", "P5", "Q19"))
        self.assertEqual(s3_apply.STEPS["putback30"], ("Q20", "P6", "L20", "L17", "L6"))
        self.assertEqual(s3_apply.STEPS["apply4224_30"], ("N16", "H5", "K16", "K19", "T5", "F19"))
        self.assertEqual(s3_apply.STEPS["putback4224_30"], ("F20", "T6", "K20", "K17", "H6", "N17"))
        self.assertEqual(s3_apply.APPLIES["apply30"], "putback30")
        self.assertEqual(s3_apply.APPLIES["apply4224_30"], "putback4224_30")
        for form in ("apply", "putback", "apply4224", "putback4224", "realrows", "realrows-putback"):   # the earlier forms are unchanged
            self.assertFalse(set(s3_apply.STEPS[form]) & set(NEW_STEPS), form)

    def test_plans_of_the_new_forms(self):
        cases = [
            (("apply30",), ["check", "L5", "L16", "L19", "S16", "C19", "P5", "Q19"]),
            (("apply30", "--no-meta"), ["check", "L5", "L16", "N19", "S16", "C19", "P5", "Q19"]),
            (("apply30", "--no-screen"), ["check", "L5", "L16", "L19", "P5", "Q19"]),
            (("putback30",), ["C20", "S17", "Q20", "P6", "L20", "L17", "L6"]),
            (("putback30", "--no-screen"), ["Q20", "P6", "L20", "L17", "L6"]),
            (("apply4224_30",), ["check", "N16", "H5", "K16", "K19", "S16", "C19", "T5", "F19"]),
            (("apply4224_30", "--no-meta"), ["check", "N16", "H5", "K16", "J19", "S16", "C19", "T5", "F19"]),
            (("apply4224_30", "--rate300"), ["check", "N16", "H5", "K16", "R19", "S16", "C19", "T5", "W19"]),
            (("putback4224_30",), ["C20", "S17", "F20", "T6", "K20", "K17", "H6", "N17"]),
            (("putback4224_30", "--rate300"), ["C20", "S17", "W20", "T6", "R20", "K17", "H6", "N17"]),
            (("apply30", "--big6"), ["check", "L5", "L16", "L19", "S16", "C19", "P5", "Q19", "G37"]),
        ]
        for args, want in cases:
            with self.subTest(args=args):
                r, steps = dry_run(*args)
                self.assertEqual(r.returncode, 0, (r.stdout[-400:], r.stderr[-400:]))
                self.assertEqual(steps, want)
                self.assertIn("nothing was sent to any device", r.stdout)
                self.assertIn("WARNING: ", r.stdout)
                self.assertIn("NOT RUN ON A CAMERA", r.stdout)
                enc = [k for k in steps if k in ("K19", "J19", "R19", "F19", "W19")]
                if args[0] == "apply4224_30":     # the guards cannot tell the encoder variants apart: the pairing is fixed in s3_apply.py
                    self.assertIn(enc, (["K19", "F19"], ["J19", "F19"], ["R19", "W19"]))
                if args[0].startswith("putback"):  # the 29.97p steps go first: after L6 / H6 their put back cannot run
                    first_30p = min(steps.index(k) for k in steps if k[0] in NEW_PREFIXES)
                    base = [k for k in steps if k in ("L20", "L17", "L6", "K20", "R20", "K17", "H6", "N17")]
                    self.assertTrue(all(steps.index(k) > first_30p for k in base))
                    self.assertTrue(all(steps.index(k) < steps.index(base[0]) for k in steps if k[0] in NEW_PREFIXES))

    def test_refused_combinations(self):
        for args in (("apply30", "--rate300"), ("putback30", "--rate300"), ("putback30", "--no-meta"),
                     ("putback4224_30", "--no-meta"), ("apply4224_30", "--no-meta", "--rate300")):
            with self.subTest(args=args):
                r, steps = dry_run(*args)
                self.assertNotEqual(r.returncode, 0)
                self.assertEqual(steps, [])
                self.assertIn("Nothing was sent", r.stdout + r.stderr)

    def test_undo_hint_after_a_stop(self):
        seq = ("check", "L5", "L16", "L19", "S16", "C19", "P5", "Q19")
        before = s3_apply.undo_hint("apply30", seq, "L19")     # stopped before P5: putback30 would stop at P6, so the base put back
        self.assertIn("s3_apply.py putback,", before)
        self.assertIn("P5 was never applied", before)
        after = s3_apply.undo_hint("apply30", seq, "Q19")
        self.assertIn("s3_apply.py putback30", after)
        seq = ("check", "N16", "H5", "K16", "R19", "S16", "C19", "T5", "W19")
        self.assertIn("s3_apply.py putback4224 --rate300,", s3_apply.undo_hint("apply4224_30", seq, "K16", " --rate300"))
        self.assertIn("s3_apply.py putback4224_30 --rate300", s3_apply.undo_hint("apply4224_30", seq, "W19", " --rate300"))
        self.assertEqual(s3_apply.undo_hint("apply4224", ("N16", "H5"), "H5"),   # the earlier forms: the text as before
                         "(To undo the steps that passed without a cold boot: s3_apply.py putback4224; a step with nothing to undo says NOTHING TO DO.)")

    def test_launchers_and_desktop_options(self):
        launchers = {
            "open_gate_apply_30p": "apply30", "open_gate_putback_30p": "putback30",
            "open_gate_apply_4224x2816_30p": "apply4224_30", "open_gate_putback_4224x2816_30p": "putback4224_30",
            "open_gate_apply_4224x2816_30p_300mbps": "apply4224_30 --rate300",
            "open_gate_apply_4224x2816_30p_no_meta": "apply4224_30 --no-meta",
            "open_gate_putback_4224x2816_30p_300mbps": "putback4224_30 --rate300",
        }
        for name, form in launchers.items():
            with self.subTest(launcher=name):
                mac = (ROOT / "macos" / (name + ".command")).read_text(encoding="utf8")
                win = (ROOT / "windows" / (name + ".cmd")).read_text(encoding="utf8")
                self.assertIn('run.sh" apply %s "$@"' % form, mac)
                self.assertIn('s3_apply.py" %s %%*' % form, win)
                self.assertTrue(os.access(ROOT / "macos" / (name + ".command"), os.X_OK))
                for text in (mac, win):
                    self.assertIn("based on Arcane Lantern's work", text)
                    self.assertNotIn("LOCAL", text)
                    if "putback" in name or "300mbps" in name or "no_meta" in name:
                        self.assertIn("NOT RUN ON A CAMERA", text)
        opts = json.loads((ROOT / "desktop/kit_options.json").read_text(encoding="utf8"))
        actions = {tuple(a["args"]): a for a in opts["actions"]}
        for args in (("apply30",), ("putback30",), ("apply4224_30",), ("apply4224_30", "--rate300"), ("apply4224_30", "--no-meta"),
                     ("putback4224_30",), ("putback4224_30", "--rate300")):
            self.assertIn(args, actions)
            self.assertNotIn("LOCAL", actions[args]["text"])
            if args[0].startswith("putback") or len(args) > 1:
                self.assertIn("NOT RUN ON A CAMERA", actions[args]["text"])

    def test_generators_rebuild_the_committed_files(self):
        fw = _find_firmware()
        if not fw:
            self.skipTest("A7S III 5.01 firmware files not present (set A7S3_CPAPP_B / A7S3_FW_DIR to regenerate the 29.97p designs)")
        if not (GEN / "fw_s3_501.py").is_file():
            self.skipTest("the 29.97p generators are not in windows/tools/modding/s3/ yet")
        env = dict(os.environ)
        if "cpapp-b.bin" in fw:
            env["A7S3_CPAPP_B"] = str(fw["cpapp-b.bin"])
        if "av-cam.bin" in fw:
            env["A7S3_FW_DIR"] = str(fw["av-cam.bin"].parents[1])   # .../dev: fw_s3_501.fw_path looks in <dir>/<partition>[_unpacked]/<path>
        with tempfile.TemporaryDirectory() as tmp:
            for script, needs, committed in GENERATORS:
                with self.subTest(generator=script):
                    if not (GEN / script).is_file():
                        self.skipTest("%s is not in windows/tools/modding/s3/ yet" % script)
                    missing = [n for n in needs if n not in fw]
                    if missing:
                        self.skipTest("%s needs %s (not found)" % (script, ", ".join(missing)))
                    if not committed.is_file():
                        self.skipTest("%s is not committed yet" % committed.relative_to(ROOT))
                    r = subprocess.run([sys.executable, "-I", "-B", str(GEN / script), "--out-dir", tmp],
                                       capture_output=True, text=True, encoding="utf8", errors="replace", cwd=str(ROOT), env=env)
                    self.assertEqual(r.returncode, 0, (script, r.stdout[-600:], r.stderr[-600:]))
                    out = Path(tmp) / committed.name
                    self.assertTrue(out.is_file(), "%s did not write %s" % (script, committed.name))
                    self.assertEqual(out.read_bytes(), committed.read_bytes(),
                                     "%s: the regenerated %s differs from the committed one" % (script, committed.name))


if __name__ == "__main__":
    unittest.main()
