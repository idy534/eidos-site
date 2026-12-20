"""Behavioral tests for the teaching example only."""
import sqlite3
import unittest
from unittest.mock import patch

from mini_harness import Action, Lab, PowerCut, scripted


def allow(_action):
    return True


write = Action("write", "42", "w1")
done = Action("finish", "done")


class LessonTests(unittest.TestCase):
    def setUp(self):
        self.lab = Lab()
        self.addCleanup(self.lab.close)

    def test_model_receives_observation(self):
        def inspect(history):
            if not history:
                return write
            if "read 42" not in history:
                return Action("read")
            return done
        result = self.lab.run(inspect, allow)
        self.assertTrue(result["accepted"])
        self.assertIn("read 42", result["observations"])

    def test_wrong_value_can_be_written_but_fails_acceptance(self):
        result = self.lab.run(scripted(Action("write", "142", "w1"), done), allow)
        self.assertEqual(result["calls"], {"w1": "written"})
        self.assertFalse(result["accepted"])

    def test_unsupported_tool_never_asks_for_permission(self):
        result = self.lab.run(scripted(Action("other")), self.fail)
        self.assertEqual(result["status"], "invalid")
        self.assertFalse(self.lab.target.exists())

    def test_missing_file_cannot_pass(self):
        result = self.lab.run(scripted(done), self.fail)
        self.assertEqual(result["status"], "succeeded")
        self.assertFalse(result["accepted"])

    def test_refusal_leaves_no_intent(self):
        result = self.lab.run(scripted(write), lambda _: False)
        self.assertEqual((result["status"], result["calls"]), ("denied", {}))
        self.assertFalse(self.lab.target.exists())

    def test_failed_event_rolls_back_intent(self):
        with patch.object(self.lab, "note", side_effect=sqlite3.OperationalError("injected")):
            with self.assertRaises(sqlite3.OperationalError):
                self.lab.run(scripted(write), allow)
        self.assertEqual(self.lab.snapshot()["calls"], {})
        self.assertFalse(self.lab.target.exists())

    def test_same_id_reuses_observation(self):
        result = self.lab.run(scripted(write, write, done), allow)
        self.assertEqual(result["observations"].count("wrote w1"), 1)
        self.assertIn("reused w1", result["observations"])

    def test_reuse_preserves_a_later_edit_and_rechecks_current_file(self):
        def model(history):
            if "wrote w1" not in history:
                return write
            if "reused w1" not in history:
                # Simulate an independent edit between two proposals.
                self.lab.target.write_bytes(b"24")
                return write
            return done
        result = self.lab.run(model, allow)
        self.assertEqual(result["observations"].count("wrote w1"), 1)
        self.assertIn("reused w1", result["observations"])
        self.assertEqual(self.lab.target.read_bytes(), b"24")
        self.assertEqual(result["status"], "succeeded")
        self.assertIs(result["accepted"], False)

    def test_conflicting_id_cannot_replace_old_write(self):
        result = self.lab.run(scripted(write, Action("write", "24", "w1")), allow)
        self.assertEqual(result["status"], "conflict")
        self.assertEqual(self.lab.target.read_bytes(), b"42")

    def check_cut(self, position, expected_on_disk):
        with self.assertRaises(PowerCut):
            self.lab.run(scripted(write), allow, cut=position)
        self.assertEqual(self.lab.target.exists(), expected_on_disk)
        status = self.lab.reopen()
        self.assertEqual(status["status"], "interrupted")
        self.assertEqual(status["calls"], {"w1": "unknown"})
        self.assertEqual(self.lab.run(self.fail, self.fail), status)
        self.assertEqual(self.lab.target.exists(), expected_on_disk)

    def test_cut_after_intent(self):
        self.check_cut("before", False)

    def test_cut_after_write(self):
        self.check_cut("after", True)

    def test_late_reply_loses_to_cancel(self):
        def delayed(_observations):
            self.lab.end("canceled")
            return write
        self.assertEqual(self.lab.run(delayed, self.fail)["status"], "canceled")
        self.assertFalse(self.lab.target.exists())

    def test_cancel_while_awaiting_permission(self):
        def delayed(_action):
            self.lab.end("canceled")
            return True
        self.assertEqual(self.lab.run(scripted(write), delayed)["status"], "canceled")
        self.assertFalse(self.lab.target.exists())

    def test_no_progress_is_bounded(self):
        result = self.lab.run(lambda _: Action("read"), self.fail, budget=2)
        self.assertEqual(result["status"], "budget_exhausted")
        self.assertEqual(result["observations"].count("read <missing>"), 2)


if __name__ == "__main__":
    unittest.main()
