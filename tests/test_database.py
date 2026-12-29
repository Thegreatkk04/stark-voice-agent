import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import psycopg

from scenarios import DEMO
from service import Simulator
from storage import Database


@unittest.skipUnless(os.getenv("STARKPY_DB_TEST") == "1", "start Compose and set STARKPY_DB_TEST=1")
class DatabaseChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = Database()

    def test_all_calls_and_mirrors(self):
        sim = Simulator(self.db)
        for i, event in enumerate(DEMO, 1):
            sim.call(*event, event_id=f"evt-{i:02}")
        report = self.db.report(sim.sid)
        self.assertEqual(len(report["responses"]), 10)
        self.assertEqual(len(report["handoffs"]), 2)
        self.assertEqual(len(report["schedule"]), 11)
        self.assertTrue(all(row["mirrored"] for row in report["responses"]))
        self.assertEqual(self.db.calls.count_documents({"session_id": sim.sid}), 10)
        self.assertEqual(Simulator(self.db, sim.sid).call("V08", "1")["decision"], "suppressed")

    def test_parallel_webhook(self):
        sid = uuid4().hex
        sims = [Simulator(self.db, sid), Simulator(self.db, sid)]
        with ThreadPoolExecutor(2) as pool:
            replies = list(pool.map(lambda sim: sim.call("V02", "2", event_id="retry-02"), sims))
        self.assertEqual(replies[0], replies[1])
        self.assertEqual(len(self.db.report(sid)["responses"]), 1)
        self.assertEqual(len(self.db.load(sid)[0]["waitlist"]), 3)

    def test_overlapping_requests_for_last_slot(self):
        sim = Simulator(self.db)
        sim.call(*DEMO[2])  # Only Sumit is free for S4 now.
        clients = [Simulator(self.db, sim.sid) for _ in range(2)]
        with ThreadPoolExecutor(2) as pool:
            calls = [pool.submit(client.call, vid, "3", "Not working, near Gate 4, 4 to 6 pm")
                     for client, vid in zip(clients, ("V01", "V05"))]
            self.assertCountEqual([c.result()["decision"] for c in calls], ["rescheduled", "slot_full"])

    def test_database_rejects_a_collision(self):
        sim = Simulator(self.db)
        with self.assertRaises(psycopg.errors.UniqueViolation):
            with self.db.connect() as conn:
                conn.execute("UPDATE schedule SET slot_id='S1' WHERE session_id=%s AND visit_id='V02'", (sim.sid,))
