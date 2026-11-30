import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "windows/tools/camera_tests/CT6_memory_read_check"))
import s3_apply  # noqa: E402  (adds CT1 folder to sys.path)
import ct1_common as c  # noqa: E402
import one_session as osn  # noqa: E402
import s3_run  # noqa: E402

R = s3_run.R


class ServiceMountTests(unittest.TestCase):
    def _run_known_answer(self, fault):
        lib = s3_run.use("check")

        def body(session, cam, _lib):
            s3_run.known_answer(session, cam)

        return R.simulate(lib, body, fault=fault)

    def test_premounted_unit_sends_zero_mount_packets(self):
        session, sim, stopped = self._run_known_answer(None)
        self.assertIsNone(stopped)
        self.assertEqual(R.sent(session), ["SET_FILE_PATH", "GET_FILE2"])
        self.assertEqual(sim.mount_log, [])
        self.assertNotIn("jiritsu_mount", session.results)

        lib = s3_run.use("check")
        session, sim, stopped = R.simulate(lib, R.body_run, fault=None)
        self.assertIsNone(stopped)
        self.assertEqual(sim.mount_log, [])
        self.assertNotIn("JIRITSU_MOUNT", R.sent(session))

    def test_unmounted_unit_mounts_once_completes_and_unmounts_in_finally(self):
        session, sim, stopped = self._run_known_answer("nomount")
        self.assertIsNone(stopped)
        self.assertEqual(
            R.sent(session),
            ["SET_FILE_PATH", "GET_FILE2", "JIRITSU_MOUNT", "SET_FILE_PATH", "GET_FILE2", "JIRITSU_MOUNT"],
        )
        self.assertEqual(sim.mount_log, ["0000", "0001"])
        self.assertFalse(sim.mounted)
        self.assertEqual(sim.unexpected, [])
        self.assertEqual(session.results["jiritsu_mount"], {"status": R.ST_OK, "unmount_status": R.ST_OK})

    def test_unmounted_unit_full_check_and_one_session_plan(self):
        lib = s3_run.use("check")
        session, sim, stopped = R.simulate(lib, R.body_run, fault="nomount")
        names = R.sent(session)
        self.assertIsNone(stopped)
        self.assertEqual(sim.unexpected, [])
        self.assertEqual(sim.mount_log, ["0000", "0001"])
        self.assertFalse(sim.mounted)
        self.assertEqual(names.count("JIRITSU_MOUNT"), 2)
        self.assertLess(names.index("JIRITSU_MOUNT"), names.index("SET_FILE2"))
        self.assertEqual(names[-1], "JIRITSU_MOUNT")

        plan = s3_apply.plan_for(s3_apply.STEPS["apply"] + s3_apply.STEPS["screen"], True)
        _, ad = s3_apply.engine()
        libs = osn.libraries(plan, ad)
        with s3_apply.simulated_check():
            s_multi, sim_multi, stop_multi = osn.simulate(
                plan, libs, ad, fault="nomount", judge=lambda step, facts: (True, "ok", False)
            )
        multi_names = R.sent(s_multi)
        self.assertIsNone(stop_multi)
        self.assertEqual(sim_multi.unexpected, [])
        self.assertEqual(s_multi.results["one_session"]["done"], len(plan))
        self.assertEqual(sim_multi.mount_log, ["0000", "0001"])
        self.assertEqual(multi_names.count("JIRITSU_MOUNT"), 2)
        self.assertEqual(multi_names[-1], "JIRITSU_MOUNT")
        self.assertFalse(sim_multi.mounted)

    def test_mid_session_failure_still_unmounts_in_finally(self):
        lib = s3_run.use("check")

        def body(session, cam, _lib):
            s3_run.known_answer(session, cam)
            raise c.StopTest("mid-session failure")

        session, sim, stopped = R.simulate(lib, body, fault="nomount")
        self.assertEqual(stopped, "mid-session failure")
        self.assertEqual(sim.mount_log, ["0000", "0001"])
        self.assertFalse(sim.mounted)
        self.assertEqual(R.sent(session)[-1], "JIRITSU_MOUNT")

    def test_failed_mount_stops_cleanly_with_no_writes_and_no_unmount(self):
        lib = s3_run.use("check")
        session, sim, stopped = R.simulate(lib, R.body_run, fault="mountfail")
        self.assertIsNotNone(stopped)
        self.assertIn("JIRITSU_MOUNT", stopped)
        self.assertIn("0x1000000d", stopped)
        self.assertEqual(sim.mount_log, ["0000"])
        self.assertEqual(R.sent(session), ["SET_FILE_PATH", "GET_FILE2", "JIRITSU_MOUNT"])
        self.assertNotIn("SET_FILE2", R.sent(session))
        self.assertFalse(sim.mounted)

    def test_guard_allows_only_0000_and_0001_and_refuses_format_and_card_mount(self):
        lib = s3_run.use("check")
        rules = R.rules(lib)
        for form, allowed in (
            (b"\x00\x00", True),
            (b"\x00\x01", True),
            (b"\x01\x00", False),
            (b"\x01\x01", False),
            (b"\x00\x02", False),
            (b"\x00", False),
            (b"", False),
            (b"\x00\x00\x00", False),
        ):
            pkt = struct.pack("<HH", 0x1001, R.JIRITSU_MOUNT) + form
            if allowed:
                self.assertEqual(c.classify_service_packet(c.PFUNC_ADJUST, pkt, rules), "JIRITSU_MOUNT")
            else:
                with self.assertRaises(c.GuardRefusal):
                    c.classify_service_packet(c.PFUNC_ADJUST, pkt, rules)

        for fmt_payload in (b"\x00", b"\x00\x00", b""):
            pkt = struct.pack("<HH", 0x1001, 0x4003) + fmt_payload
            with self.assertRaises(c.GuardRefusal):
                c.classify_service_packet(c.PFUNC_ADJUST, pkt, rules)

    def test_guard_stateful_mount_and_unmount_rules(self):
        lib = s3_run.use("check")
        rules = R.rules(lib)
        g = R.Guard.__new__(R.Guard)
        g.mounted = False
        g.rules = rules
        with self.assertRaises(c.GuardRefusal):
            R.Guard.send(g, c.PFUNC_ADJUST, struct.pack("<HH", 0x1001, R.JIRITSU_MOUNT) + b"\x00\x01")
        g.mounted = True
        with self.assertRaises(c.GuardRefusal):
            R.Guard.send(g, c.PFUNC_ADJUST, struct.pack("<HH", 0x1001, R.JIRITSU_MOUNT) + b"\x00\x00")

    def test_status_text_includes_mount_codes(self):
        for code in (0x10000004, 0x10000005, 0x1000000D, 0x1000000E):
            self.assertIn(code, R.STATUS_TEXT)
            self.assertNotIn("not a status this script knows", R.text(code))


if __name__ == "__main__":
    unittest.main()
