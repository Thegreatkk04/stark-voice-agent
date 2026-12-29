"""Small demo repository. Each session isolates its own ten scheduled visits."""
import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pymongo import MongoClient
from pymongo.errors import PyMongoError

ROOT = Path(__file__).resolve().parent
POSTGRES = "postgresql://demo:local-demo-only@127.0.0.1:15432/starkpy"


class Conflict(RuntimeError):
    """Someone else committed a different turn while we were interpreting the text."""


class Database:
    def __init__(self):
        self.dsn = os.getenv("STARKPY_POSTGRES", POSTGRES)
        self.mongo = MongoClient(os.getenv("STARKPY_MONGO", "mongodb://127.0.0.1:57017/"),
                                 serverSelectionTimeoutMS=3000, socketTimeoutMS=4000)
        self.calls = self.mongo.starkpy.calls
        with self.connect() as conn:
            conn.execute((ROOT / "db/schema.sql").read_text(encoding="utf8"))

    def connect(self):
        return psycopg.connect(self.dsn, connect_timeout=5, row_factory=dict_row)

    def seed(self, sid, data):
        with self.connect() as conn:
            created = conn.execute("INSERT INTO sessions (session_id,state) VALUES (%s,%s) "
                                   "ON CONFLICT DO NOTHING RETURNING session_id", (sid, Jsonb(data))).fetchone()
            if not created:
                return
            with conn.cursor() as cur:
                cur.executemany("INSERT INTO customers(session_id,customer_id,name) VALUES (%s,%s,%s)",
                                [(sid, k, v) for k, v in data["customers"].items()])
                cur.executemany("INSERT INTO technicians VALUES (%s,%s,%s)",
                                [(sid, k, v) for k, v in data["technicians"].items()])
                cur.executemany("INSERT INTO slots VALUES (%s,%s,%s)",
                                [(sid, k, v) for k, v in data["slots"].items()])
            self.project(conn, sid, data)

    @staticmethod
    def project(conn, sid, data):
        # Replace only this isolated, small session's derived rows in the same transaction.
        with conn.cursor() as cur:
            cur.execute("DELETE FROM schedule WHERE session_id=%s", (sid,))
            cur.execute("DELETE FROM waitlist WHERE session_id=%s", (sid,))
            cur.executemany("INSERT INTO visits VALUES (%s,%s,%s,%s,%s,%s,%s) "
                            "ON CONFLICT (session_id,visit_id) DO UPDATE SET "
                            "status=EXCLUDED.status,review=EXCLUDED.review",
                            [(sid, v["visit_id"], v["customer_id"], v["appliance"], v["visit_date"],
                              v["status"], v.get("review", False)) for v in data["visits"]])
            cur.executemany("INSERT INTO schedule VALUES (%s,%s,%s,%s,%s)",
                            [(sid, v["visit_id"], v["technician_id"], v["visit_date"], v["slot_id"])
                             for v in data["visits"] if v["status"] != "cancelled"])
            cur.executemany("INSERT INTO waitlist VALUES (%s,%s,%s,%s,%s)",
                            [(sid, n, w["customer_id"], w["appliance"], w["preferred_slot_id"])
                             for n, w in enumerate(data["waitlist"], 1)])
            cur.executemany("UPDATE customers SET do_not_call=true WHERE session_id=%s AND customer_id=%s",
                            [(sid, cid) for cid in data["opt_out"]])

    def load(self, sid):
        with self.connect() as conn:
            row = conn.execute("SELECT state,revision FROM sessions WHERE session_id=%s", (sid,)).fetchone()
            return row["state"], row["revision"]

    def lookup(self, sid, event):
        with self.connect() as conn:
            row = conn.execute("SELECT document FROM call_responses WHERE session_id=%s AND event_id=%s",
                               (sid, event)).fetchone()
            return row["document"] if row else None

    def commit(self, sid, rev, data, doc):
        with self.connect() as conn:
            row = conn.execute("UPDATE sessions SET state=%s, revision=revision+1 "
                               "WHERE session_id=%s AND revision=%s RETURNING revision",
                               (Jsonb(data), sid, rev)).fetchone()
            if row is None:
                raise Conflict("Session changed. Re-read before applying this event.")
            self.project(conn, sid, data)
            conn.execute("INSERT INTO call_responses(session_id,event_id,visit_id,keypad,outcome,decision,document) "
                         "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                         (sid, doc["event_id"], doc["visit_id"], doc["key"], doc["event"], doc["decision"], Jsonb(doc)))
        self.flush(sid)

    def flush(self, sid):
        # The committed outbox survives a Mongo outage. Retrying the same _id is safe.
        with self.connect() as conn:
            rows = conn.execute("SELECT event_id,document FROM call_responses "
                                "WHERE session_id=%s AND NOT mirrored", (sid,)).fetchall()
            for row in rows:
                try:
                    self.calls.replace_one({"_id": f"{sid}/{row['event_id']}"}, row["document"], upsert=True)
                except PyMongoError:
                    return False
                conn.execute("UPDATE call_responses SET mirrored=true WHERE session_id=%s AND event_id=%s",
                             (sid, row["event_id"]))
        return True

    def report(self, sid):
        if not self.flush(sid):
            raise RuntimeError("MongoDB unavailable. SQL has saved the responses for retry.")
        with self.connect() as conn:
            schedule = conn.execute((ROOT / "db/tomorrow.sql").read_text(encoding="utf8"), (sid,)).fetchall()
            events = conn.execute("SELECT event_id,visit_id,keypad,outcome,decision,mirrored FROM call_responses "
                                  "WHERE session_id=%s ORDER BY recorded_at", (sid,)).fetchall()
        return {"session_id": sid, "schedule": schedule, "responses": events,
                "example": self.calls.find_one({"session_id": sid}, sort=[("event_id", 1)]),
                "handoffs": list(self.calls.find({"session_id": sid, "human_handoff": True},
                                                 {"_id": 0, "visit_id": 1, "event_id": 1, "reason": 1,
                                                  "ticket.priority": 1}).sort("event_id"))}
