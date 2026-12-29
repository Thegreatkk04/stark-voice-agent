import json
import unittest
from pathlib import Path

from agents.details import Details, stated_slot
from scenarios import CASES, DEMO
from service import Simulator, validate


class Calls(unittest.TestCase):
    def test_required_cases(self):
        for name, vid, key, text, expected in CASES:
            with self.subTest(name):
                sim = Simulator()
                doc = sim.call(vid, key, text)
                self.assertEqual(doc["decision"], expected)
                for field in ("status", "slot_id", "technician_id"):
                    self.assertEqual(doc["before"][field], doc["after"][field])
                self.assertEqual(doc["human_handoff"], name in
                                 ("Changed intent", "Vague time", "Burning smell", "Unknown cost"))
                if doc["human_handoff"]:
                    self.assertTrue(doc["after"]["review"])
                    self.assertIn("human_handoff", doc["path"])

    def test_confirmation_and_hindi(self):
        for case in (DEMO[0], DEMO[-1]):
            result = Simulator().call(*case)
            self.assertEqual(result["decision"], "confirmed")
            self.assertTrue(all(result["extracted"].values()))

    def test_cancel_once(self):
        sim = Simulator()
        first = sim.call("V02", "2", event_id="same-event")
        second = sim.call("V02", "2", event_id="same-event")
        self.assertEqual(first, second)
        self.assertEqual(sim.call("V02", "2")["decision"], "already_cancelled")
        self.assertEqual(len(sim.data["waitlist"]), 3)
        self.assertEqual(sim.data["visits"][-1]["customer_id"], "C11")
        self.assertEqual(sim.data["visits"][-1]["status"], "pending_confirmation")
        validate(sim.data)

    def test_move_and_fill_released_slot(self):
        sim = Simulator()
        doc = sim.call(*DEMO[2])
        self.assertEqual(doc["decision"], "rescheduled")
        self.assertEqual(doc["after"]["slot_id"], "S4")
        self.assertEqual(sim.data["visits"][-1]["customer_id"], "C13")
        self.assertEqual(sim.data["visits"][-1]["slot_id"], "S3")
        validate(sim.data)

    def test_opt_out_suppresses_all_future_calls(self):
        sim = Simulator()
        sim.call("V01", "")
        sim.call("V01", "1", "Please don't call me again")
        self.assertFalse(sim.data["retries"])
        blocked = sim.call("V01", "2")
        self.assertEqual(blocked["decision"], "suppressed")
        self.assertEqual(blocked["transcript"], [])
        self.assertEqual(blocked["after"]["status"], "pending_confirmation")

    def test_bounded_wrong_key_and_no_answer(self):
        for key in ("", "7"):
            sim = Simulator()
            sim.call("V02", key)
            doc = sim.call("V02", key)
            self.assertTrue(doc["human_handoff"])
            self.assertFalse(sim.data["retries"])
            self.assertEqual(len(sim.history), 2)
            self.assertEqual(sim.call("V02", "2")["decision"], "review_pending")

    def test_follow_up_retains_fields(self):
        sim = Simulator()
        self.assertEqual(sim.call("V01", "1", "No cooling, near Red Gate")["decision"], "ask_details")
        self.assertEqual(sim.call("V01", "1", "10 to 12")["decision"], "confirmed")

    def test_known_and_unknown_price(self):
        known = Simulator().call("V01", "1", "What is the inspection fee?")
        unknown = Simulator().call("V01", "1", "What is the total repair cost after inspection?")
        self.assertEqual(known["faq_id"], "visit_fee")
        self.assertIn("299", known["reply"])
        self.assertNotIn("299", unknown["reply"])
        self.assertEqual(unknown["faq_id"], "missing")
        self.assertTrue(unknown["human_handoff"])

    def test_failure_is_atomic(self):
        sim = Simulator(mode="fail")
        with self.assertRaises(TimeoutError):
            sim.call(*DEMO[0])
        self.assertEqual(sim.data["visits"][0]["status"], "pending_confirmation")
        self.assertFalse(sim.history)

    def test_no_guessing(self):
        for phrase in ("after lunch", "10 to 12 or 2 to 4", "2 to 4 am", "11 to 2", "before 4"):
            self.assertIsNone(stated_slot(phrase))

    def test_training_jsonl(self):
        records = Path(__file__).parents[1].joinpath("data/training.jsonl").read_text(encoding="utf8").splitlines()
        self.assertEqual(len(records), 10)
        for line in records:
            item = json.loads(line)
            Details.model_validate(item["output"])
            self.assertEqual(stated_slot(item["input"]), item["output"]["slot"])
